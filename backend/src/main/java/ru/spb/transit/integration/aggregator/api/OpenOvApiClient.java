package ru.spb.transit.integration.aggregator.api;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.google.transit.realtime.GtfsRealtime;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;
import ru.spb.transit.integration.aggregator.model.ApiRecord;
import ru.spb.transit.integration.aggregator.api.ApiClient;
import ru.spb.transit.integration.aggregator.api.MockTransportApiClient;
import ru.spb.transit.integration.aggregator.api.OpenOvApiClient;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.time.Instant;

@Component
public class OpenOvApiClient implements ApiClient {

    private static final Logger log = LoggerFactory.getLogger(OpenOvApiClient.class);

    private static final String VEHICLE_POSITIONS_URL = "https://gtfs.ovapi.nl/nl/vehiclePositions.pb";

    private static final String TRIP_UPDATES_URL = "https://gtfs.ovapi.nl/nl/tripUpdates.pb";

    private static final int POLLING_INTERVAL_SECONDS = 120;

    private final HttpClient httpClient;
    private final ObjectMapper objectMapper;

    public OpenOvApiClient() {
        this.httpClient = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(15)).build();

        this.objectMapper = new ObjectMapper();
    }

    @Override
    public String getName() {
        return "openov";
    }

    @Override
    public int getPollingIntervalSeconds(int defaultIntervalSeconds) {
        return POLLING_INTERVAL_SECONDS;
    }

    @Override
    public ApiRecord fetch() throws Exception {
        Instant receivedAt = Instant.now();

        log.info("Получение Vehicle Positions от OpenOV");
        GtfsRealtime.FeedMessage vehicleFeed = downloadFeed(VEHICLE_POSITIONS_URL);

        log.info("Получение Trip Updates от OpenOV");
        GtfsRealtime.FeedMessage tripFeed = downloadFeed(TRIP_UPDATES_URL);

        ObjectNode data = objectMapper.createObjectNode();
        ArrayNode routes = data.putArray("routes");

        data.put("country", "NL");
        data.put("region", "Netherlands");

        int vehicleCount = parseVehiclePositions(vehicleFeed, routes, receivedAt);

        int tripUpdateCount = parseTripUpdates(tripFeed, routes, receivedAt);

        log.info("OpenOV: получено {} позиций транспорта и {} обновлений поездок",
                vehicleCount, tripUpdateCount);

        return new ApiRecord(getName(), receivedAt, data);
    }

    private GtfsRealtime.FeedMessage downloadFeed(String url)
            throws IOException, InterruptedException {

        HttpRequest request = HttpRequest.newBuilder().uri(URI.create(url))
                .timeout(Duration.ofSeconds(30)).header("User-Agent", "SPB-Route-Reliability/1.0")
                .header("Accept", "application/x-protobuf").GET().build();

        HttpResponse<byte[]> response = httpClient.send(request, HttpResponse.BodyHandlers.ofByteArray());

        int statusCode = response.statusCode();

        if (statusCode == 429) {
            String retryAfter = response.headers().firstValue("Retry-After").orElse("не указан");

            throw new IOException("OpenOV вернул HTTP 429 Too Many Requests. Retry-After: "
                            + retryAfter);
        }

        if (statusCode != 200) {
            throw new IOException("Ошибка OpenOV: HTTP " + statusCode + ", URL: " + url);
        }

        byte[] body = response.body();

        if (body == null || body.length == 0) {
            throw new IOException("OpenOV вернул пустой файл: " + url);
        }

        return GtfsRealtime.FeedMessage.parseFrom(body);
    }

    private int parseVehiclePositions(GtfsRealtime.FeedMessage feed, ArrayNode routes, Instant receivedAt) {
        int count = 0;

        for (GtfsRealtime.FeedEntity entity : feed.getEntityList()) {
            if (!entity.hasVehicle()) {
                continue;
            }

            GtfsRealtime.VehiclePosition vehicle = entity.getVehicle();

            if (!vehicle.hasPosition()) {
                continue;
            }

            GtfsRealtime.Position position = vehicle.getPosition();

            ObjectNode route = routes.addObject();

            route.put("eventType", "VEHICLE_POSITION");
            route.put("entityId", entity.getId());

            route.put("latitude", position.getLatitude());
            route.put("longitude", position.getLongitude());

            route.put("country", "NL");

            if (vehicle.hasTrip()) {
                GtfsRealtime.TripDescriptor trip = vehicle.getTrip();

                putIfNotBlank(route, "tripId", trip.getTripId());
                putIfNotBlank(route, "routeId", trip.getRouteId());
            }

            if (vehicle.hasVehicle()) {
                putIfNotBlank(route, "vehicleId", vehicle.getVehicle().getId());
            }

            Instant observedAt = receivedAt;

            if (vehicle.hasTimestamp()) {
                observedAt = Instant.ofEpochSecond(vehicle.getTimestamp());
            }

            route.put("timestamp", observedAt.toString());

            count++;
        }

        return count;
    }

    private int parseTripUpdates(GtfsRealtime.FeedMessage feed, ArrayNode routes, Instant receivedAt) {
        int count = 0;

        for (GtfsRealtime.FeedEntity entity : feed.getEntityList()) {
            if (!entity.hasTripUpdate()) {
                continue;
            }

            GtfsRealtime.TripUpdate tripUpdate = entity.getTripUpdate();

            GtfsRealtime.TripDescriptor trip = tripUpdate.getTrip();

            String tripId = trip.getTripId();
            String routeId = trip.getRouteId();

            for (GtfsRealtime.TripUpdate.StopTimeUpdate stopUpdate : tripUpdate.getStopTimeUpdateList()) {

                ObjectNode route = routes.addObject();

                route.put("eventType", "TRIP_UPDATE");
                route.put("entityId", entity.getId());

                putIfNotBlank(route, "tripId", tripId);
                putIfNotBlank(route, "routeId", routeId);
                putIfNotBlank(route, "stopId", stopUpdate.getStopId());

                route.put("country", "NL");
                route.put("timestamp", receivedAt.toString());

                Integer delaySeconds = extractDelay(stopUpdate);

                if (delaySeconds != null) {
                    route.put("delaySeconds", delaySeconds);

                    route.put("status", delaySeconds > 0 ? "DELAYED" : "ON_TIME");
                } else {
                    route.put("status", "UNKNOWN");
                }

                Instant actualAt = extractActualTime(stopUpdate);

                if (actualAt != null) {
                    route.put("actualAt", actualAt.toString());
                }

                count++;
            }
        }

        return count;
    }

    private Integer extractDelay(
            GtfsRealtime.TripUpdate.StopTimeUpdate stopUpdate
    ) {
        if (stopUpdate.hasArrival()
                && stopUpdate.getArrival().hasDelay()) {
            return stopUpdate.getArrival().getDelay();
        }

        if (stopUpdate.hasDeparture()
                && stopUpdate.getDeparture().hasDelay()) {
            return stopUpdate.getDeparture().getDelay();
        }

        return null;
    }

    private Instant extractActualTime(GtfsRealtime.TripUpdate.StopTimeUpdate stopUpdate) {
        if (stopUpdate.hasArrival() && stopUpdate.getArrival().hasTime()) {
            return Instant.ofEpochSecond(stopUpdate.getArrival().getTime());
        }

        if (stopUpdate.hasDeparture() && stopUpdate.getDeparture().hasTime()) {
            return Instant.ofEpochSecond(stopUpdate.getDeparture().getTime());
        }

        return null;
    }

    private void putIfNotBlank(ObjectNode node, String field, String value) {
        if (value != null && !value.isBlank()) {
            node.put(field, value);
        }
    }
}