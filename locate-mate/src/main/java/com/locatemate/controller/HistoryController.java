package com.locatemate.controller;

import com.locatemate.dto.LocationHistoryResponse;
import com.locatemate.service.AssetService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/history")
public class HistoryController {

    private final AssetService assetService;

    public HistoryController(AssetService assetService) {
        this.assetService = assetService;
    }

    @GetMapping
    public List<LocationHistoryResponse> getRecentHistory(@RequestParam(defaultValue = "40") int limit) {
        return assetService.getRecentHistory(limit);
    }
}
