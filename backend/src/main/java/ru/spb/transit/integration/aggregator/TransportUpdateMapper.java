package ru.spb.transit.integration.aggregator;

import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.stereotype.Component;
import ru.spb.transit.domain.TransportEventType;
import ru.spb.transit.domain.TransportUpdate;
import ru.spb.transit.domain.TransportUpdateStatus;
import ru.spb.transit.integration.aggregator.model.ApiRecord;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

@Component
public class TransportUpdateMapper {

    public List<TransportUpdate> toEntities(ApiRecord record) {
        List<TransportUpdate> updates = new ArrayList<>();

        JsonNode routes = record.getData().path("routes");

        if (!routes.isArray()) {
            return updates;
        }

        for (JsonNode route : routes) {
            Instant observedAt = parseInstant(route, "timestamp").orElse(record.getTimestamp());

            JsonNode payload = route.deepCopy();

            TransportEventType eventType = parseEventType(route);

            TransportUpdate update = new TransportUpdate(record.getSource(), eventType, observedAt, payload);

            update.setRouteExternalId(firstNotNull(textOrNull(route, "routeId"), textOrNull(route, "routeNumber")));

            update.setTripExternalId(textOrNull(route, "tripId"));
            update.setVehicleExternalId(textOrNull(route, "vehicleId"));
            update.setStopExternalId(textOrNull(route, "stopId"));

            parseInstant(route, "scheduledAt").ifPresent(update::setScheduledAt);

            parseInstant(route, "actualAt").ifPresent(update::setActualAt);

            if (route.hasNonNull("delaySeconds")) {
                update.setDelaySeconds(route.path("delaySeconds").asInt());
            } else if (route.hasNonNull("delayMinutes")) {
                update.setDelaySeconds(route.path("delayMinutes").asInt() * 60);
            }

            update.setStatus(parseStatus(route));

            updates.add(update);
        }

        return updates;
    }

    private TransportEventType parseEventType(JsonNode route) {
        String value = textOrNull(route, "eventType");

        if (value == null) {
            return TransportEventType.VEHICLE_POSITION;
        }

        try {
            return TransportEventType.valueOf(value.toUpperCase());
        } catch (IllegalArgumentException exception) {
            return TransportEventType.VEHICLE_POSITION;
        }
    }

    private TransportUpdateStatus parseStatus(JsonNode route) {
        String value = textOrNull(route, "status");

        if (value != null) {
            try {
                return TransportUpdateStatus.valueOf(value.toUpperCase());
            } catch (IllegalArgumentException ignored) {
                return TransportUpdateStatus.UNKNOWN;
            }
        }

        if (route.hasNonNull("delaySeconds")) {
            return route.path("delaySeconds").asInt() > 0 ? TransportUpdateStatus.DELAYED : TransportUpdateStatus.ON_TIME;
        }

        return TransportUpdateStatus.UNKNOWN;
    }

    private String firstNotNull(String first, String second) {
        return first != null ? first : second;
    }

    private Optional<Instant> parseInstant(JsonNode node, String field) {
        String value = textOrNull(node, field);

        if (value == null) {
            return Optional.empty();
        }

        try {
            return Optional.of(Instant.parse(value));
        } catch (Exception exception) {
            return Optional.empty();
        }
    }

    private String textOrNull(JsonNode node, String field) {
        JsonNode value = node.get(field);

        if (value == null || value.isNull() || value.asText().isBlank()) {
            return null;
        }

        return value.asText();
    }
}