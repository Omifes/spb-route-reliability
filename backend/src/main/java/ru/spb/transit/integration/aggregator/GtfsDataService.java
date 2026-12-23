package ru.spb.transit.integration.aggregator;

import org.apache.commons.csv.CSVFormat;
import org.apache.commons.csv.CSVParser;
import org.apache.commons.csv.CSVRecord;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import java.io.BufferedInputStream;
import java.io.InputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.HashMap;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

@Service
public class GtfsDataService {

    private static final Logger log =
            LoggerFactory.getLogger(GtfsDataService.class);

    private static final String GTFS_URL = "https://gtfs.ovapi.nl/nl/gtfs-nl.zip";

    private final Map<String, String> routeNames = new HashMap<>();
    private final Map<String, String> stopNames = new HashMap<>();
    private final Map<String, String> tripRoutes = new HashMap<>();
    private final Map<String, String> tripOrigins = new HashMap<>();
    private final Map<String, String> tripDestinations = new HashMap<>();

    private volatile boolean loaded = false;

    public GtfsDataService() {
        loadGtfsData();
    }

    private void loadGtfsData() {
        try {
            log.info("Загрузка статического GTFS OpenOV...");

            HttpClient client = HttpClient.newBuilder()
                    .connectTimeout(Duration.ofSeconds(30))
                    .build();

            HttpRequest request = HttpRequest.newBuilder()
                    .uri(URI.create(GTFS_URL))
                    .timeout(Duration.ofMinutes(5))
                    .header("User-Agent", "SPB-Route-Reliability/1.0")
                    .GET()
                    .build();

            HttpResponse<InputStream> response = client.send(
                    request,
                    HttpResponse.BodyHandlers.ofInputStream()
            );

            if (response.statusCode() != 200) {
                throw new IllegalStateException(
                        "Ошибка загрузки GTFS: HTTP " + response.statusCode()
                );
            }

            try (ZipInputStream zip = new ZipInputStream(
                    new BufferedInputStream(response.body()))) {

                ZipEntry entry;

                while ((entry = zip.getNextEntry()) != null) {
                    switch (entry.getName()) {
                        case "routes.txt" -> readRoutes(zip);
                        case "stops.txt" -> readStops(zip);
                        case "trips.txt" -> readTrips(zip);
                        case "stop_times.txt" -> readStopTimes(zip);
                        default -> {
                        }
                    }

                    zip.closeEntry();
                }
            }

            loaded = true;

            log.info(
                    "GTFS загружен: маршрутов {}, остановок {}, поездок {}",
                    routeNames.size(),
                    stopNames.size(),
                    tripRoutes.size()
            );

        } catch (Exception e) {
            log.warn(
                    "Не удалось загрузить GTFS. Будут использоваться исходные ID: {}",
                    e.getMessage()
            );
        }
    }

    private void readRoutes(InputStream input) throws Exception {
        for (CSVRecord record : parse(input)) {
            String id = record.get("route_id");
            String shortName = record.get("route_short_name");
            String longName = record.get("route_long_name");

            String name;

            if (!shortName.isBlank() && !longName.isBlank()) {
                name = shortName + " — " + longName;
            } else if (!shortName.isBlank()) {
                name = shortName;
            } else {
                name = longName;
            }

            if (!name.isBlank()) {
                routeNames.put(id, name);
            }
        }
    }

    private void readStops(InputStream input) throws Exception {
        for (CSVRecord record : parse(input)) {
            String id = record.get("stop_id");
            String name = record.get("stop_name");

            if (!name.isBlank()) {
                stopNames.put(id, name);
            }
        }
    }

    private void readTrips(InputStream input) throws Exception {
        for (CSVRecord record : parse(input)) {
            tripRoutes.put(
                    record.get("trip_id"),
                    record.get("route_id")
            );
        }
    }

    private void readStopTimes(InputStream input) throws Exception {
        Map<String, Integer> firstSequence = new HashMap<>();
        Map<String, Integer> lastSequence = new HashMap<>();

        for (CSVRecord record : parse(input)) {
            String tripId = record.get("trip_id");
            String stopId = record.get("stop_id");

            int sequence;

            try {
                sequence = Integer.parseInt(record.get("stop_sequence"));
            } catch (NumberFormatException e) {
                continue;
            }

            if (!firstSequence.containsKey(tripId)
                    || sequence < firstSequence.get(tripId)) {

                firstSequence.put(tripId, sequence);
                tripOrigins.put(tripId, stopId);
            }

            if (!lastSequence.containsKey(tripId)
                    || sequence > lastSequence.get(tripId)) {

                lastSequence.put(tripId, sequence);
                tripDestinations.put(tripId, stopId);
            }
        }
    }

    private CSVParser parse(InputStream input) throws Exception {
        return CSVFormat.DEFAULT.builder()
                .setHeader()
                .setSkipHeaderRecord(true)
                .setIgnoreEmptyLines(true)
                .setTrim(true)
                .get()
                .parse(new java.io.InputStreamReader(
                        input,
                        java.nio.charset.StandardCharsets.UTF_8
                ));
    }

    public String getRouteName(String routeId, String tripId) {
        String effectiveRouteId = routeId;

        if ((effectiveRouteId == null || effectiveRouteId.isBlank())
                && tripId != null) {
            effectiveRouteId = tripRoutes.get(tripId);
        }

        return routeNames.getOrDefault(
                effectiveRouteId,
                effectiveRouteId
        );
    }

    public String getStopName(String stopId) {
        return stopNames.getOrDefault(stopId, stopId);
    }

    public String getOriginStopName(String tripId) {
        return getStopName(tripOrigins.get(tripId));
    }

    public String getDestinationStopName(String tripId) {
        return getStopName(tripDestinations.get(tripId));
    }

    public boolean isLoaded() {
        return loaded;
    }
}
