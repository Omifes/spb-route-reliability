package ru.spb.transit.integration.aggregator.api;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import ru.spb.transit.integration.aggregator.model.ApiRecord;

import java.time.Instant;

public class MockTransportApiClient implements ApiClient {
    private final ObjectMapper objectMapper = new ObjectMapper();

    @Override
    public String getName() {
        return "mock-transport";
    }

    @Override
    public ApiRecord fetch() throws Exception {
        Instant now = Instant.now();

        String json = """
                {
                  "routes": [
                    {
                      "routeNumber": "321",
                      "vehicleId": "TRAM-321-001",
                      "stopId": "12345",
                      "stopName": "Невский проспект",
                      "latitude": 59.9343,
                      "longitude": 30.3351,
                      "delayMinutes": 3,
                      "scheduledAt": "%s",
                      "status": "DELAYED"
                    },
                    {
                      "routeNumber": "321",
                      "vehicleId": "TRAM-321-001",
                      "stopId": "67890",
                      "stopName": "Университет",
                      "latitude": 59.9311,
                      "longitude": 30.3609,
                      "delayMinutes": 3,
                      "scheduledAt": "%s",
                      "status": "DELAYED"
                    }
                  ]
                }
                """.formatted(
                now.plusSeconds(600),
                now.plusSeconds(900)
        );

        JsonNode data = objectMapper.readTree(json);
        return new ApiRecord(getName(), now, data);
    }
}