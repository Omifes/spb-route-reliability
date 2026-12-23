package ru.spb.transit.reliability;

import java.math.BigDecimal;

public record ReliabilitySummary(
        int periodDays,
        long tripsCount,
        long delayedTrips,
        long cancelledTrips,
        BigDecimal averageDelayMinutes,
        BigDecimal delayedTripsPercent,
        BigDecimal cancellationPercent,
        RiskLevel riskLevel,
        boolean dataSufficient
) {
}
