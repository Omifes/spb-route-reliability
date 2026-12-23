
package ru.spb.transit.web;

import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import org.springframework.data.domain.PageRequest;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import ru.spb.transit.domain.TransportUpdate;
import ru.spb.transit.integration.aggregator.GtfsDataService;
import ru.spb.transit.repository.TransportUpdateRepository;
import ru.spb.transit.web.dto.TransportUpdateResponse;

import java.util.List;

@Validated
@RestController
@RequestMapping("/api/transport/updates")
public class TransportUpdateController {

    private final TransportUpdateRepository transportUpdateRepository;
    private final GtfsDataService gtfsDataService;

    public TransportUpdateController(
            TransportUpdateRepository transportUpdateRepository,
            GtfsDataService gtfsDataService) {
        this.transportUpdateRepository = transportUpdateRepository;
        this.gtfsDataService = gtfsDataService;
    }

    @GetMapping
    public List<TransportUpdateResponse> findLatest(
            @RequestParam(defaultValue = "12")
            @Min(1) @Max(100) int limit,

            @RequestParam(required = false)
            String source) {

        var pageable = PageRequest.of(0, limit);

        var updates = (source == null || source.isBlank())
                ? transportUpdateRepository.findAllByOrderByReceivedAtDesc(pageable)
                : transportUpdateRepository.findBySourceIgnoreCaseOrderByReceivedAtDesc(source, pageable);

        return updates.stream()
                .map(this::toResponse)
                .toList();
    }

    private TransportUpdateResponse toResponse(TransportUpdate update) {
        String routeName = gtfsDataService.getRouteName(
                update.getRouteExternalId(),
                update.getTripExternalId()
        );

        String stopName = gtfsDataService.getStopName(
                update.getStopExternalId()
        );

        String originStopName = gtfsDataService.getOriginStopName(
                update.getTripExternalId()
        );

        String destinationStopName = gtfsDataService.getDestinationStopName(
                update.getTripExternalId()
        );

        return new TransportUpdateResponse(
                update.getId(),
                update.getSource(),
                update.getRouteExternalId(),
                update.getStopExternalId(),
                update.getTripExternalId(),
                update.getVehicleExternalId(),
                update.getEventType(),
                update.getObservedAt(),
                update.getScheduledAt(),
                update.getActualAt(),
                update.getDelaySeconds(),
                update.getStatus(),
                update.getPayload(),
                update.getReceivedAt(),
                routeName,
                stopName,
                originStopName,
                destinationStopName
        );
    }
}
