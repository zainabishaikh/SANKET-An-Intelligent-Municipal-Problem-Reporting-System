package com.locatemate.service;

import com.locatemate.dto.LocationRequest;
import com.locatemate.dto.LocationResponse;
import com.locatemate.exception.ConflictException;
import com.locatemate.exception.ResourceNotFoundException;
import com.locatemate.model.Location;
import com.locatemate.model.LocationType;
import com.locatemate.repository.AssetRepository;
import com.locatemate.repository.LocationRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.*;

@Service
public class LocationService {

    private final LocationRepository locationRepository;
    private final AssetRepository assetRepository;

    public LocationService(LocationRepository locationRepository, AssetRepository assetRepository) {
        this.locationRepository = locationRepository;
        this.assetRepository = assetRepository;
    }

    @Transactional(readOnly = true)
    public List<LocationResponse> findAll() {
        List<Location> locations = locationRepository.findAllByOrderByNameAsc();
        Map<Long, Long> countsByLocation = loadAssetCounts();
        return locations.stream()
                .map(loc -> toResponse(loc, countsByLocation.getOrDefault(loc.getId(), 0L)))
                .sorted(Comparator.comparing(LocationResponse::fullPath, String.CASE_INSENSITIVE_ORDER))
                .toList();
    }

    @Transactional(readOnly = true)
    public LocationResponse findById(Long id) {
        Location location = getLocationEntity(id);
        long count = assetRepository.countByLocationId(id);
        return toResponse(location, count);
    }

    @Transactional
    public LocationResponse create(LocationRequest request) {
        Location location = new Location();
        location.setName(request.name().trim());
        location.setType(request.type() != null ? request.type() : LocationType.OTHER);
        location.setDescription(trimToNull(request.description()));

        if (request.parentId() != null) {
            Location parent = getLocationEntity(request.parentId());
            location.setParent(parent);
        }

        Location saved = locationRepository.save(location);
        return toResponse(saved, 0L);
    }

    @Transactional
    public LocationResponse update(Long id, LocationRequest request) {
        Location location = getLocationEntity(id);
        location.setName(request.name().trim());
        location.setType(request.type() != null ? request.type() : LocationType.OTHER);
        location.setDescription(trimToNull(request.description()));

        if (request.parentId() == null) {
            location.setParent(null);
        } else {
            if (request.parentId().equals(id)) {
                throw new IllegalArgumentException("A location cannot be its own parent");
            }
            Location parent = getLocationEntity(request.parentId());
            ensureNoCycle(id, parent);
            location.setParent(parent);
        }

        Location saved = locationRepository.save(location);
        long count = assetRepository.countByLocationId(id);
        return toResponse(saved, count);
    }

    @Transactional
    public void delete(Long id) {
        Location location = getLocationEntity(id);
        long childCount = locationRepository.countByParentId(id);
        if (childCount > 0) {
            throw new ConflictException("Cannot delete location because it contains " + childCount + " sub-location(s)");
        }
        long assetCount = assetRepository.countByLocationId(id);
        if (assetCount > 0) {
            throw new ConflictException("Cannot delete location because it holds " + assetCount + " asset(s). Move them first.");
        }
        locationRepository.delete(location);
    }

    @Transactional(readOnly = true)
    public Location getLocationEntity(Long id) {
        return locationRepository.findById(id)
                .orElseThrow(() -> new ResourceNotFoundException("Location not found with id: " + id));
    }

    /**
     * Resolves a human-readable hierarchical path such as "Home > Bedroom > Study Desk".
     */
    public String buildFullPath(Location location) {
        if (location == null) {
            return "Unassigned";
        }
        Deque<String> segments = new ArrayDeque<>();
        Set<Long> visited = new HashSet<>();
        Location current = location;
        while (current != null && visited.add(current.getId())) {
            segments.addFirst(current.getName());
            current = current.getParent();
        }
        return String.join(" > ", segments);
    }

    private void ensureNoCycle(Long targetId, Location candidateParent) {
        Set<Long> visited = new HashSet<>();
        Location current = candidateParent;
        while (current != null && visited.add(current.getId())) {
            if (current.getId().equals(targetId)) {
                throw new IllegalArgumentException("Invalid parent location: creates a circular hierarchy");
            }
            current = current.getParent();
        }
    }

    private Map<Long, Long> loadAssetCounts() {
        Map<Long, Long> counts = new HashMap<>();
        for (Object[] row : assetRepository.countGroupedByLocationId()) {
            Long locId = (Long) row[0];
            Long count = (Long) row[1];
            counts.put(locId, count);
        }
        return counts;
    }

    private LocationResponse toResponse(Location location, long assetCount) {
        Location parent = location.getParent();
        return new LocationResponse(
                location.getId(),
                location.getName(),
                location.getType(),
                location.getDescription(),
                parent != null ? parent.getId() : null,
                parent != null ? parent.getName() : null,
                buildFullPath(location),
                assetCount,
                location.getCreatedAt()
        );
    }

    private String trimToNull(String value) {
        if (value == null) {
            return null;
        }
        String trimmed = value.trim();
        return trimmed.isEmpty() ? null : trimmed;
    }
}
