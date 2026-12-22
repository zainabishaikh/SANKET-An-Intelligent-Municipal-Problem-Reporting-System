package com.locatemate.service;

import com.locatemate.dto.AssetRequest;
import com.locatemate.dto.LendAssetRequest;
import com.locatemate.dto.LocationRequest;
import com.locatemate.dto.MoveAssetRequest;
import com.locatemate.model.AssetCategory;
import com.locatemate.model.AssetStatus;
import com.locatemate.model.LocationType;
import com.locatemate.repository.AssetRepository;
import com.locatemate.repository.LocationRepository;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.CommandLineRunner;
import org.springframework.stereotype.Component;

import java.math.BigDecimal;
import java.time.LocalDate;

@Component
public class DataSeeder implements CommandLineRunner {

    private final LocationRepository locationRepository;
    private final AssetRepository assetRepository;
    private final LocationService locationService;
    private final AssetService assetService;

    @Value("${locatemate.seed.enabled:true}")
    private boolean seedEnabled;

    public DataSeeder(
            LocationRepository locationRepository,
            AssetRepository assetRepository,
            LocationService locationService,
            AssetService assetService
    ) {
        this.locationRepository = locationRepository;
        this.assetRepository = assetRepository;
        this.locationService = locationService;
        this.assetService = assetService;
    }

    @Override
    public void run(String... args) {
        if (!seedEnabled || locationRepository.count() > 0 || assetRepository.count() > 0) {
            return;
        }

        // Build realistic hierarchical storage locations
        var home = locationService.create(new LocationRequest("Home", LocationType.BUILDING, "Primary residence", null));
        var bedroom = locationService.create(new LocationRequest("Master Bedroom", LocationType.ROOM, "Second floor bedroom", home.id()));
        var studyDesk = locationService.create(new LocationRequest("Study Desk", LocationType.FURNITURE, "Wooden desk near window", bedroom.id()));
        var topDrawer = locationService.create(new LocationRequest("Top Drawer", LocationType.CONTAINER, "Lockable drawer for important docs", studyDesk.id()));
        var blueFolder = locationService.create(new LocationRequest("Blue Document Folder", LocationType.FOLDER, "Waterproof travel & ID folder", topDrawer.id()));
        var wardrobeSafe = locationService.create(new LocationRequest("Wardrobe Safe", LocationType.CONTAINER, "Digital PIN locker inside wardrobe", bedroom.id()));
        var hallway = locationService.create(new LocationRequest("Hallway", LocationType.ROOM, "Main entrance corridor", home.id()));
        var keyHook = locationService.create(new LocationRequest("Wall Key Rack", LocationType.OTHER, "Magnetic holder by front door", hallway.id()));
        var backpack = locationService.create(new LocationRequest("Everyday Backpack", LocationType.CONTAINER, "Work & travel laptop backpack", studyDesk.id()));

        // Seed personal documents & physical assets
        var passport = assetService.create(new AssetRequest(
                "Indian Passport",
                AssetCategory.DOCUMENT,
                "Z4829104",
                AssetStatus.STORED,
                wardrobeSafe.id(),
                LocalDate.now().minusYears(9).minusMonths(10),
                LocalDate.now().plusDays(38),
                null,
                "travel,identity,official",
                "Keep inside waterproof sleeve"
        ));
        assetService.move(passport.id(), new MoveAssetRequest(
                blueFolder.id(),
                AssetStatus.STORED,
                "Moved to travel folder ahead of upcoming renewal"
        ));

        assetService.create(new AssetRequest(
                "Property Sale Deed & Registry",
                AssetCategory.DOCUMENT,
                "REG-2021-8841",
                AssetStatus.STORED,
                wardrobeSafe.id(),
                LocalDate.of(2021, 6, 14),
                null,
                null,
                "legal,property,original",
                "Original stamped papers in sealed envelope"
        ));

        assetService.create(new AssetRequest(
                "Vehicle Insurance Policy",
                AssetCategory.FINANCIAL,
                "POL-994120",
                AssetStatus.STORED,
                topDrawer.id(),
                LocalDate.now().minusMonths(11),
                LocalDate.now().plusDays(19),
                new BigDecimal("18500.00"),
                "car,insurance,renewal",
                "Hardcopy certificate + PUC copy"
        ));

        assetService.create(new AssetRequest(
                "MacBook Pro 14\"",
                AssetCategory.ELECTRONICS,
                "C02ZN3L9MD6R",
                AssetStatus.IN_USE,
                backpack.id(),
                LocalDate.of(2024, 2, 10),
                LocalDate.of(2027, 2, 10),
                new BigDecimal("179000.00"),
                "work,laptop,applecare",
                "Charger kept in front zip pocket"
        ));

        var ssd = assetService.create(new AssetRequest(
                "Samsung T7 2TB Backup SSD",
                AssetCategory.ELECTRONICS,
                "S6XNNS0T81204",
                AssetStatus.STORED,
                topDrawer.id(),
                LocalDate.of(2024, 8, 5),
                null,
                new BigDecimal("14999.00"),
                "backup,photos,encrypted",
                "Contains family photo archive & tax PDFs"
        ));
        assetService.lend(ssd.id(), new LendAssetRequest(
                "Rohan Mehta",
                "+91 98765 43210",
                LocalDate.now().minusDays(2),
                "Lent for transferring wedding video footage"
        ));

        assetService.create(new AssetRequest(
                "Main Door Spare Keys (Set of 2)",
                AssetCategory.KEYS,
                "KEY-SET-B",
                AssetStatus.STORED,
                keyHook.id(),
                null,
                null,
                null,
                "home,spare,emergency",
                "Tagged with green keyring"
        ));
    }
}
