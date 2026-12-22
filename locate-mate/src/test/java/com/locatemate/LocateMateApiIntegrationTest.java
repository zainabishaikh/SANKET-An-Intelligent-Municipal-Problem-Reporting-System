package com.locatemate;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import java.time.LocalDate;

import static org.hamcrest.Matchers.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
class LocateMateApiIntegrationTest {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    @Test
    void fullAssetLocationAndHistoryLifecycle() throws Exception {
        // 1. Create parent and child locations
        MvcResult homeRes = mockMvc.perform(post("/api/locations")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"name":"Apartment","type":"BUILDING","description":"Main flat"}
                                """))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.fullPath").value("Apartment"))
                .andReturn();
        long homeId = objectMapper.readTree(homeRes.getResponse().getContentAsString()).get("id").asLong();

        MvcResult drawerRes = mockMvc.perform(post("/api/locations")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"name":"Desk Drawer","type":"CONTAINER","parentId":%d}
                                """.formatted(homeId)))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.fullPath").value("Apartment > Desk Drawer"))
                .andReturn();
        long drawerId = objectMapper.readTree(drawerRes.getResponse().getContentAsString()).get("id").asLong();

        MvcResult safeRes = mockMvc.perform(post("/api/locations")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"name":"Wall Safe","type":"CONTAINER","parentId":%d}
                                """.formatted(homeId)))
                .andExpect(status().isCreated())
                .andReturn();
        long safeId = objectMapper.readTree(safeRes.getResponse().getContentAsString()).get("id").asLong();

        // 2. Create asset inside Desk Drawer (auto-logs CREATED)
        String expirySoon = LocalDate.now().plusDays(15).toString();
        MvcResult assetRes = mockMvc.perform(post("/api/assets")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {
                                  "name":"Passport",
                                  "category":"DOCUMENT",
                                  "serialOrDocNumber":"P900123",
                                  "status":"STORED",
                                  "locationId":%d,
                                  "expiryDate":"%s",
                                  "tags":"travel,id"
                                }
                                """.formatted(drawerId, expirySoon)))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.locationPath").value("Apartment > Desk Drawer"))
                .andExpect(jsonPath("$.expiringSoon").value(true))
                .andReturn();
        long assetId = objectMapper.readTree(assetRes.getResponse().getContentAsString()).get("id").asLong();

        // 3. Cannot delete location while it holds an asset
        mockMvc.perform(delete("/api/locations/" + drawerId))
                .andExpect(status().isConflict());

        // 4. Move asset to Wall Safe
        mockMvc.perform(post("/api/assets/" + assetId + "/move")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"locationId":%d,"status":"STORED","note":"Secured after trip"}
                                """.formatted(safeId)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.locationPath").value("Apartment > Wall Safe"));

        // 5. Lend and return asset
        mockMvc.perform(post("/api/assets/" + assetId + "/lend")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"borrowerName":"Aarav","borrowerContact":"9999999999","note":"Visa submission"}
                                """))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("LENT_OUT"))
                .andExpect(jsonPath("$.borrowerName").value("Aarav"));

        mockMvc.perform(post("/api/assets/" + assetId + "/return")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"locationId":%d,"note":"Returned safely"}
                                """.formatted(safeId)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("STORED"))
                .andExpect(jsonPath("$.borrowerName").value(nullValue()));

        // 6. Verify immutable location history log has all 4 events in reverse chronological order
        MvcResult historyRes = mockMvc.perform(get("/api/assets/" + assetId + "/history"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$", hasSize(4)))
                .andExpect(jsonPath("$[0].eventType").value("RETURNED"))
                .andExpect(jsonPath("$[1].eventType").value("LENT_OUT"))
                .andExpect(jsonPath("$[2].eventType").value("MOVED"))
                .andExpect(jsonPath("$[3].eventType").value("CREATED"))
                .andReturn();

        JsonNode historyJson = objectMapper.readTree(historyRes.getResponse().getContentAsString());
        assert historyJson.get(2).get("fromLocationPath").asText().equals("Apartment > Desk Drawer");
        assert historyJson.get(2).get("toLocationPath").asText().equals("Apartment > Wall Safe");

        // 7. Verify dashboard summary & CSV export
        mockMvc.perform(get("/api/dashboard/summary"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.totalAssets", greaterThanOrEqualTo(1)))
                .andExpect(jsonPath("$.expiringSoonCount", greaterThanOrEqualTo(1)));

        mockMvc.perform(get("/api/assets/export/csv"))
                .andExpect(status().isOk())
                .andExpect(header().string("Content-Type", containsString("text/csv")))
                .andExpect(content().string(containsString("Passport")));
    }
}
