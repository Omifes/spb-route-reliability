-- Нагрузочные данные для отдельной БД spb_transit_load.
-- Запускается после миграций Flyway (приложение стартует первым).
--
-- Параметры psql (необязательные):
--   -v users=50 -v trips_per_user=20 -v updates=200000 -v days=365
--
-- Повторный запуск безопасен: справочники дополняются по ключу,
-- а поездки/обновления вставляются только в пустые таблицы.

\if :{?users}
\else
\set users 50
\endif

\if :{?trips_per_user}
\else
\set trips_per_user 20
\endif

\if :{?updates}
\else
\set updates 200000
\endif

\if :{?days}
\else
\set days 365
\endif

BEGIN;

-- Пользователи нагрузки. Хеш BCrypt cost=4 для пароля "secret":
-- низкая стоимость выбрана намеренно, чтобы Basic Auth не стал
-- доминирующим узким местом. В production используется cost=10.
INSERT INTO users (email, password_hash, display_name)
SELECT 'load' || g || '@spb.local',
       '$2a$04$J6GOQAc//qzvUTO5IaOsLe.J2kuAvkv7q9YGiN/VyMaJ2q7JHRN5O',
       'Load User ' || g
FROM generate_series(1, :users) AS g
WHERE NOT EXISTS (
    SELECT 1 FROM users u WHERE u.email = 'load' || g || '@spb.local'
);

-- Маршруты.
INSERT INTO routes (external_id, name, type)
VALUES
    ('321', 'Трамвай 21', 'TRAM'),
    ('7', 'Трамвай 7', 'TRAM'),
    ('39', 'Автобус 39', 'BUS'),
    ('181', 'Автобус 181', 'BUS'),
    ('55', 'Троллейбус 55', 'TROLLEYBUS')
ON CONFLICT (external_id) DO NOTHING;

-- По 10 остановок на маршрут.
INSERT INTO stops (external_id, name, latitude, longitude)
SELECT 'S-' || r.external_id || '-' || i,
       'Остановка ' || r.external_id || '-' || i,
       (59.850000 + i * 0.010000)::numeric(9, 6),
       (30.200000 + i * 0.010000)::numeric(9, 6)
FROM routes r
CROSS JOIN generate_series(1, 10) AS i
WHERE r.external_id IN ('321', '7', '39', '181', '55')
ON CONFLICT (external_id) DO NOTHING;

INSERT INTO route_stops (route_id, direction_id, sequence_number, stop_id)
SELECT r.id, 0, i, s.id
FROM routes r
CROSS JOIN generate_series(1, 10) AS i
JOIN stops s ON s.external_id = 'S-' || r.external_id || '-' || i
WHERE r.external_id IN ('321', '7', '39', '181', '55')
ON CONFLICT (route_id, direction_id, sequence_number) DO NOTHING;

-- Поездки пользователей: маршрут 321, от первой остановки к последней.
INSERT INTO saved_trips (user_id, route_id, direction_id,
                         from_stop_id, to_stop_id, name, arrival_time)
SELECT u.id, r.id, 0,
       s_from.id,
       s_to.id,
       'Нагрузочная поездка ' || g,
       time '07:00' + ((g % 10) * interval '1 hour')
FROM users u
JOIN routes r ON r.external_id = '321'
JOIN stops s_from ON s_from.external_id = 'S-321-1'
JOIN stops s_to ON s_to.external_id = 'S-321-10'
CROSS JOIN generate_series(1, :trips_per_user) AS g
WHERE u.email LIKE 'load%@spb.local'
  AND NOT EXISTS (SELECT 1 FROM saved_trips st WHERE st.user_id = u.id);

-- Суточная статистика по всем остановкам всех маршрутов.
INSERT INTO historical_statistics (
    route_id, stop_id, stat_date, trips_count, delayed_trips,
    cancelled_trips, average_delay, median_delay, max_delay)
SELECT rs.route_id,
       rs.stop_id,
       current_date - g,
       20,
       (g % 7) + 1,
       CASE WHEN g % 30 = 0 THEN 1 ELSE 0 END,
       (2.00 + (g % 10))::numeric(8, 2),
       (2.00 + (g % 8))::numeric(8, 2),
       (10.00 + (g % 5))::numeric(8, 2)
FROM route_stops rs
CROSS JOIN generate_series(0, :days - 1) AS g
WHERE rs.direction_id = 0
ON CONFLICT (route_id, stop_id, stat_date) DO NOTHING;

-- Сырые обновления агрегатора за последние сутки.
INSERT INTO transport_updates (
    source, route_external_id, stop_external_id, trip_external_id,
    vehicle_external_id, event_type, observed_at, scheduled_at, actual_at,
    delay_seconds, status, payload, received_at)
SELECT 'load-seed',
       routes.external_id,
       'S-' || routes.external_id || '-' || (1 + (g % 10)),
       'trip-' || (g % 10000),
       'veh-' || (g % 500),
       'TRIP_UPDATE',
       now() - ((g % 86400) * interval '1 second'),
       now() - ((g % 86400) * interval '1 second') + interval '5 minutes',
       now() - ((g % 86400) * interval '1 second')
           + interval '5 minutes' + ((g % 600) - 60) * interval '1 second',
       (g % 600) - 60,
       CASE
           WHEN g % 10 = 0 THEN 'DELAYED'
           WHEN g % 37 = 0 THEN 'CANCELLED'
           ELSE 'ON_TIME'
       END,
       jsonb_build_object('route', routes.external_id, 'delaySeconds', (g % 600) - 60),
       now() - ((g % 86400) * interval '1 second') + interval '1 second'
FROM generate_series(1, :updates) AS g
CROSS JOIN LATERAL (
    SELECT (ARRAY['321', '7', '39', '181', '55'])[1 + (g % 5)] AS external_id
) AS routes
WHERE NOT EXISTS (SELECT 1 FROM transport_updates);

COMMIT;

ANALYZE users;
ANALYZE routes;
ANALYZE stops;
ANALYZE route_stops;
ANALYZE saved_trips;
ANALYZE historical_statistics;
ANALYZE transport_updates;

\echo 'Load data ready'