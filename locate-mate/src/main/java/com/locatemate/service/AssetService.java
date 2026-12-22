package com.locatemate.service;

import com.locatemate.dto.*;
import com.locatemate.exception.ConflictException;
import com.locatemate.exception.ResourceNotFoundException;
import com.locatemate.model.*;
import com.locatemate.repository.AssetRepository;
import com.locatemate.repository.LocationHistoryRepository;
import org.springframework.data.domain.PageRequest;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.util.List;
import java.util.Locale;
import java.util.Objects;

@Service
public class AssetService {

    private static final int DEFAULT_EXPIRY_ALERT_DAYS = 60;

    private final AssetRepository assetRepository;
    private final LocationHistoryRepository historyRepository;
    private final LocationService locationService;

    public AssetService(
            AssetRepository assetRepository,
            LocationHistoryRepository historyRepository,
            LocationService locationService
    ) {
        this.assetRepository = assetRepository;
        this.historyRepository = historyRepository;
        this.locationService = locationService;
    }

    @Transactional(readOnly = true)
    public List<AssetResponse> findAll(
            String query,
            AssetCategory category,
            AssetStatus status,
            Long locationId,
            Integer expiringDays
    ) {
        List<Asset> assets = assetRepository.findFiltered(category, status, locationId);
        String needle = query != null ? query.trim().toLowerCase(Locale.ROOT) : "";
        LocalDate expiryCutoff = (expiringDays != null && expiringDays >= 0)
                ? LocalDate.now().plusDays(expiringDays)
                : null;

        return assets.stream()
                .map(this::toResponse)
                .filter(dto -> matchesSearch(dto, needle))
                .filter(dto -> expiryCutoff == null || (dto.expiryDate() != null && !dto.expiryDate().isAfter(expiryCutoff)))
                .toList();
    }

    @Transactional(readOnly = true)
    public AssetResponse findById(Long id) {
        return toResponse(getAssetEntity(id));
    }

    @Transactional
    public AssetResponse create(AssetRequest request) {
        Asset asset = new Asset();
        applyRequestFields(asset, request);
        Asset saved = assetRepository.save(asset);

        String path = locationService.buildFullPath(saved.getLocation());
        recordHistory(
                saved,
                HistoryEventType.CREATED,
                null,
                path,
                null,
                saved.getStatus().name(),
                null,
                "Initial inventory entry"
        );
        return toResponse(saved);
    }

    @Transactional
    public AssetResponse update(Long id, AssetRequest request) {
        Asset asset = getAssetEntity(id);
        String previousPath = locationService.buildFullPath(asset.getLocation());
        AssetStatus previousStatus = asset.getStatus();

        applyRequestFields(asset, request);
        Asset saved = assetRepository.save(asset);

        String newPath = locationService.buildFullPath(saved.getLocation());
        boolean locationChanged = !Objects.equals(previousPath, newPath);
        boolean statusChanged = previousStatus != saved.getStatus();

        if (locationChanged || statusChanged) {
            HistoryEventType eventType = locationChanged ? HistoryEventType.MOVED : HistoryEventType.UPDATED;
            recordHistory(
                    saved,
                    eventType,
                    previousPath,
                    newPath,
                    previousStatus.name(),
                    saved.getStatus().name(),
                    null,
                    "Updated via asset details"
            );
        }
        return toResponse(saved);
    }

    @Transactional
    public void delete(Long id) {
        Asset asset = getAssetEntity(id);
        assetRepository.delete(asset);
    }

    @Transactional
    public AssetResponse move(Long id, MoveAssetRequest request) {
        Asset asset = getAssetEntity(id);
        String fromPath = locationService.buildFullPath(asset.getLocation());
        AssetStatus previousStatus = asset.getStatus();

        Location targetLocation = locationService.getLocationEntity(request.locationId());
        String toPath = locationService.buildFullPath(targetLocation);

        asset.setLocation(targetLocation);
        AssetStatus nextStatus = request.status() != null
                ? request.status()
                : (previousStatus == AssetStatus.MISSING || previousStatus == AssetStatus.LENT_OUT
                        ? AssetStatus.STORED
                        : previousStatus);
        if (nextStatus != AssetStatus.LENT_OUT) {
            clearBorrowerFields(asset);
        }
        asset.setStatus(nextStatus);

        Asset saved = assetRepository.save(asset);
        HistoryEventType eventType = resolveMoveEventType(previousStatus, nextStatus);
        recordHistory(
                saved,
                eventType,
                fromPath,
                toPath,
                previousStatus.name(),
                nextStatus.name(),
                null,
                trimToNull(request.note())
        );
        return toResponse(saved);
    }

    @Transactional
    public AssetResponse lend(Long id, LendAssetRequest request) {
        Asset asset = getAssetEntity(id);
        if (asset.getStatus() == AssetStatus.LENT_OUT) {
            throw new ConflictException("Asset is already lent out to " + asset.getBorrowerName());
        }

        String currentPath = locationService.buildFullPath(asset.getLocation());
        AssetStatus previousStatus = asset.getStatus();

        asset.setStatus(AssetStatus.LENT_OUT);
        asset.setBorrowerName(request.borrowerName().trim());
        asset.setBorrowerContact(trimToNull(request.borrowerContact()));
        asset.setLentDate(LocalDate.now());
        asset.setExpectedReturnDate(request.expectedReturnDate());

        Asset saved = assetRepository.save(asset);
        recordHistory(
                saved,
                HistoryEventType.LENT_OUT,
                currentPath,
                "With " + saved.getBorrowerName(),
                previousStatus.name(),
                AssetStatus.LENT_OUT.name(),
                saved.getBorrowerName(),
                trimToNull(request.note())
        );
        return toResponse(saved);
    }

    @Transactional
    public AssetResponse returnAsset(Long id, ReturnAssetRequest request) {
        Asset asset = getAssetEntity(id);
        if (asset.getStatus() != AssetStatus.LENT_OUT) {
            throw new ConflictException("Asset is not currently lent out");
        }

        String borrower = asset.getBorrowerName();
        String fromPath = borrower != null ? "With " + borrower : locationService.buildFullPath(asset.getLocation());
        if (request != null && request.locationId() != null) {
            Location returnLocation = locationService.getLocationEntity(request.locationId());
            asset.setLocation(returnLocation);
        }

        asset.setStatus(AssetStatus.STORED);
        clearBorrowerFields(asset);

        Asset saved = assetRepository.save(asset);
        String toPath = locationService.buildFullPath(saved.getLocation());
        recordHistory(
                saved,
                HistoryEventType.RETURNED,
                fromPath,
                toPath,
                AssetStatus.LENT_OUT.name(),
                AssetStatus.STORED.name(),
                borrower,
                request != null ? trimToNull(request.note()) : null
        );
        return toResponse(saved);
    }

    @Transactional
    public AssetResponse changeStatus(Long id, StatusChangeRequest request) {
        Asset asset = getAssetEntity(id);
        if (request.status() == AssetStatus.LENT_OUT) {
            throw new IllegalArgumentException("Use the lend endpoint to mark an asset as lent out with borrower details");
        }

        AssetStatus previousStatus = asset.getStatus();
        String currentPath = locationService.buildFullPath(asset.getLocation());
        String actor = previousStatus == AssetStatus.LENT_OUT ? asset.getBorrowerName() : null;

        clearBorrowerFields(asset);
        asset.setStatus(request.status());
        Asset saved = assetRepository.save(asset);

        HistoryEventType eventType = switch (request.status()) {
            case MISSING -> HistoryEventType.MARKED_MISSING;
            case IN_USE -> HistoryEventType.CHECKED_OUT;
            case STORED -> previousStatus == AssetStatus.MISSING
                    ? HistoryEventType.FOUND
                    : HistoryEventType.CHECKED_IN;
            case LENT_OUT -> HistoryEventType.LENT_OUT;
        };

        recordHistory(
                saved,
                eventType,
                currentPath,
                currentPath,
                previousStatus.name(),
                saved.getStatus().name(),
                actor,
                trimToNull(request.note())
        );
        return toResponse(saved);
    }

    @Transactional(readOnly = true)
    public List<LocationHistoryResponse> getAssetHistory(Long assetId) {
        getAssetEntity(assetId);
        return historyRepository.findByAssetIdOrderByLoggedAtDescIdDesc(assetId).stream()
                .map(this::toHistoryResponse)
                .toList();
    }

    @Transactional(readOnly = true)
    public List<LocationHistoryResponse> getRecentHistory(int limit) {
        int safeLimit = Math.max(1, Math.min(limit, 100));
        return historyRepository.findRecentWithAsset(PageRequest.of(0, safeLimit)).stream()
                .map(this::toHistoryResponse)
                .toList();
    }

    @Transactional(readOnly = true)
    public String exportCsv() {
        List<AssetResponse> assets = findAll(null, null, null, null, null);
        StringBuilder sb = new StringBuilder();
        sb.append("ID,Name,Category,SerialOrDocNumber,Status,LocationPath,PurchaseOrIssueDate,ExpiryDate,EstimatedValue,BorrowerName,ExpectedReturnDate,Tags,Notes\n");
        for (AssetResponse a : assets) {
            sb.append(csvCell(a.id()))
                    .append(',').append(csvCell(a.name()))
                    .append(',').append(csvCell(a.category()))
                    .append(',').append(csvCell(a.serialOrDocNumber()))
                    .append(',').append(csvCell(a.status()))
                    .append(',').append(csvCell(a.locationPath()))
                    .append(',').append(csvCell(a.purchaseOrIssueDate()))
                    .append(',').append(csvCell(a.expiryDate()))
                    .append(',').append(csvCell(a.estimatedValue()))
                    .append(',').append(csvCell(a.borrowerName()))
                    .append(',').append(csvCell(a.expectedReturnDate()))
                    .append(',').append(csvCell(a.tags()))
                    .append(',').append(csvCell(a.notes()))
                    .append('\n');
        }
        return sb.toString();
    }

    public AssetResponse toResponse(Asset asset) {
        Location loc = asset.getLocation();
        LocalDate today = LocalDate.now();
        LocalDate expiry = asset.getExpiryDate();
        boolean expired = expiry != null && expiry.isBefore(today);
        boolean expiringSoon = expiry != null && !expired && !expiry.isAfter(today.plusDays(DEFAULT_EXPIRY_ALERT_DAYS));
        boolean overdue = asset.getStatus() == AssetStatus.LENT_OUT
                && asset.getExpectedReturnDate() != null
                && asset.getExpectedReturnDate().isBefore(today);

        return new AssetResponse(
                asset.getId(),
                asset.getName(),
                asset.getCategory(),
                asset.getSerialOrDocNumber(),
                asset.getStatus(),
                loc != null ? loc.getId() : null,
                loc != null ? loc.getName() : null,
                locationService.buildFullPath(loc),
                asset.getPurchaseOrIssueDate(),
                expiry,
                expiringSoon,
                expired,
                asset.getEstimatedValue(),
                asset.getTags(),
                asset.getNotes(),
                asset.getBorrowerName(),
                asset.getBorrowerContact(),
                asset.getLentDate(),
                asset.getExpectedReturnDate(),
                overdue,
                asset.getCreatedAt(),
                asset.getUpdatedAt()
        );
    }

    public LocationHistoryResponse toHistoryResponse(LocationHistory entry) {
        return new LocationHistoryResponse(
                entry.getId(),
                entry.getAsset().getId(),
                entry.getAsset().getName(),
                entry.getEventType(),
                entry.getFromLocationPath(),
                entry.getToLocationPath(),
                entry.getPreviousStatus(),
                entry.getNewStatus(),
                entry.getActorOrBorrower(),
                entry.getNote(),
                entry.getLoggedAt()
        );
    }

    private Asset getAssetEntity(Long id) {
        return assetRepository.findById(id)
                .orElseThrow(() -> new ResourceNotFoundException("Asset not found with id: " + id));
    }

    private void applyRequestFields(Asset asset, AssetRequest request) {
        asset.setName(request.name().trim());
        asset.setCategory(request.category() != null ? request.category() : AssetCategory.OTHER);
        asset.setSerialOrDocNumber(trimToNull(request.serialOrDocNumber()));
        asset.setStatus(request.status() != null ? request.status() : AssetStatus.STORED);
        asset.setPurchaseOrIssueDate(request.purchaseOrIssueDate());
        asset.setExpiryDate(request.expiryDate());
        asset.setEstimatedValue(request.estimatedValue());
        asset.setTags(trimToNull(request.tags()));
        asset.setNotes(trimToNull(request.notes()));

        if (request.locationId() != null) {
            asset.setLocation(locationService.getLocationEntity(request.locationId()));
        } else {
            asset.setLocation(null);
        }

        if (asset.getStatus() != AssetStatus.LENT_OUT) {
            clearBorrowerFields(asset);
        }
    }

    private void clearBorrowerFields(Asset asset) {
        asset.setBorrowerName(null);
        asset.setBorrowerContact(null);
        asset.setLentDate(null);
        asset.setExpectedReturnDate(null);
    }

    private HistoryEventType resolveMoveEventType(AssetStatus prev, AssetStatus next) {
        if (prev == AssetStatus.MISSING && next != AssetStatus.MISSING) {
            return HistoryEventType.FOUND;
        }
        if (prev != AssetStatus.IN_USE && next == AssetStatus.IN_USE) {
            return HistoryEventType.CHECKED_OUT;
        }
        if (prev == AssetStatus.IN_USE && next == AssetStatus.STORED) {
            return HistoryEventType.CHECKED_IN;
        }
        return HistoryEventType.MOVED;
    }

    private void recordHistory(
            Asset asset,
            HistoryEventType eventType,
            String fromPath,
            String toPath,
            String previousStatus,
            String newStatus,
            String actorOrBorrower,
            String note
    ) {
        LocationHistory entry = new LocationHistory();
        entry.setAsset(asset);
        entry.setEventType(eventType);
        entry.setFromLocationPath(fromPath);
        entry.setToLocationPath(toPath);
        entry.setPreviousStatus(previousStatus);
        entry.setNewStatus(newStatus);
        entry.setActorOrBorrower(actorOrBorrower);
        entry.setNote(note);
        historyRepository.save(entry);
    }

    private boolean matchesSearch(AssetResponse dto, String needle) {
        if (needle.isEmpty()) {
            return true;
        }
        return containsIgnoreCase(dto.name(), needle)
                || containsIgnoreCase(dto.serialOrDocNumber(), needle)
                || containsIgnoreCase(dto.tags(), needle)
                || containsIgnoreCase(dto.notes(), needle)
                || containsIgnoreCase(dto.locationPath(), needle)
                || containsIgnoreCase(dto.borrowerName(), needle);
    }

    private boolean containsIgnoreCase(String value, String needle) {
        return value != null && value.toLowerCase(Locale.ROOT).contains(needle);
    }

    private String csvCell(Object value) {
        if (value == null) {
            return "";
        }
        String text = value.toString();
        if (text.contains(",") || text.contains("\"") || text.contains("\n") || text.contains("\r")) {
            return "\"" + text.replace("\"", "\"\"") + "\"";
        }
        return text;
    }

    private String trimToNull(String value) {
        if (value == null) {
            return null;
        }
        String trimmed = value.trim();
        return trimmed.isEmpty() ? null : trimmed;
    }
}
