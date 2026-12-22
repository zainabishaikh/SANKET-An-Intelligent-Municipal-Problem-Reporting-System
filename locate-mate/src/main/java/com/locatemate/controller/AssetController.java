package com.locatemate.controller;

import com.locatemate.dto.*;
import com.locatemate.model.AssetCategory;
import com.locatemate.model.AssetStatus;
import com.locatemate.service.AssetService;
import jakarta.validation.Valid;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.nio.charset.StandardCharsets;
import java.util.List;

@RestController
@RequestMapping("/api/assets")
public class AssetController {

    private final AssetService assetService;

    public AssetController(AssetService assetService) {
        this.assetService = assetService;
    }

    @GetMapping
    public List<AssetResponse> getAllAssets(
            @RequestParam(required = false) String q,
            @RequestParam(required = false) AssetCategory category,
            @RequestParam(required = false) AssetStatus status,
            @RequestParam(required = false) Long locationId,
            @RequestParam(required = false) Integer expiringDays
    ) {
        return assetService.findAll(q, category, status, locationId, expiringDays);
    }

    @GetMapping("/{id}")
    public AssetResponse getAsset(@PathVariable Long id) {
        return assetService.findById(id);
    }

    @PostMapping
    public ResponseEntity<AssetResponse> createAsset(@Valid @RequestBody AssetRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED).body(assetService.create(request));
    }

    @PutMapping("/{id}")
    public AssetResponse updateAsset(@PathVariable Long id, @Valid @RequestBody AssetRequest request) {
        return assetService.update(id, request);
    }

    @DeleteMapping("/{id}")
    public ResponseEntity<Void> deleteAsset(@PathVariable Long id) {
        assetService.delete(id);
        return ResponseEntity.noContent().build();
    }

    @PostMapping("/{id}/move")
    public AssetResponse moveAsset(@PathVariable Long id, @Valid @RequestBody MoveAssetRequest request) {
        return assetService.move(id, request);
    }

    @PostMapping("/{id}/lend")
    public AssetResponse lendAsset(@PathVariable Long id, @Valid @RequestBody LendAssetRequest request) {
        return assetService.lend(id, request);
    }

    @PostMapping("/{id}/return")
    public AssetResponse returnAsset(@PathVariable Long id, @RequestBody(required = false) ReturnAssetRequest request) {
        return assetService.returnAsset(id, request);
    }

    @PostMapping("/{id}/status")
    public AssetResponse changeStatus(@PathVariable Long id, @Valid @RequestBody StatusChangeRequest request) {
        return assetService.changeStatus(id, request);
    }

    @GetMapping("/{id}/history")
    public List<LocationHistoryResponse> getAssetHistory(@PathVariable Long id) {
        return assetService.getAssetHistory(id);
    }

    @GetMapping("/export/csv")
    public ResponseEntity<byte[]> exportCsv() {
        byte[] csvBytes = assetService.exportCsv().getBytes(StandardCharsets.UTF_8);
        return ResponseEntity.ok()
                .header(HttpHeaders.CONTENT_DISPOSITION, "attachment; filename=\"locate-mate-inventory.csv\"")
                .contentType(new MediaType("text", "csv", StandardCharsets.UTF_8))
                .body(csvBytes);
    }
}
