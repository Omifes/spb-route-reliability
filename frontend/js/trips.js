
const Trips = {
    selectedTripId: null,

    async loadTrips() {
        const container = document.getElementById("tripsList");
        container.innerHTML = '<p class="loading">Загрузка поездок...</p>';

        try {
            const response = await Api.getTrips();
            const trips = Array.isArray(response)
                ? response
                : (response.trips || []);

            this.renderTrips(trips);
        } catch (error) {
            container.innerHTML = `<p class="error">${this.escapeHtml(error.message)}</p>`;
            App.showNotification(error.message, "error");
        }
    },

    renderTrips(trips) {
        const container = document.getElementById("tripsList");

        if (!trips.length) {
            container.innerHTML = '<p class="empty-state">Сохранённых поездок пока нет.</p>';
            return;
        }

        container.innerHTML = trips.map(trip => `
            <article class="trip-card">
                <div class="trip-card-content">
                    <h3>${this.escapeHtml(trip.name)}</h3>
                    <p>Маршрут: ${this.escapeHtml(trip.routeId)}</p>
                    <p>
                        ${this.escapeHtml(trip.fromStopId)}
                        →
                        ${this.escapeHtml(trip.toStopId)}
                    </p>
                    <p>Прибытие к: ${this.escapeHtml(trip.requiredArrivalTime)}</p>
                </div>
                <div class="trip-card-actions">
                    <button class="primary-button"
                            data-action="details"
                            data-id="${this.escapeHtml(trip.id)}">
                        Подробнее
                    </button>
                    <button class="danger-button"
                            data-action="delete"
                            data-id="${this.escapeHtml(trip.id)}">
                        Удалить
                    </button>
                </div>
            </article>
        `).join("");
    },

    async createTrip(trip) {
        try {
            await Api.createTrip(trip);
            App.showNotification("Поездка успешно создана", "success");

            document.getElementById("tripForm").reset();
            App.toggleTripForm(false);

            await this.loadTrips();
        } catch (error) {
            App.showNotification(error.message, "error");
        }
    },

    async deleteTrip(tripId) {
        if (!confirm("Удалить эту поездку?")) return;

        try {
            await Api.deleteTrip(tripId);

            if (String(this.selectedTripId) === String(tripId)) {
                this.closeDetails();
            }

            App.showNotification("Поездка удалена", "success");
            await this.loadTrips();
        } catch (error) {
            App.showNotification(error.message, "error");
        }
    },

    async showDetails(tripId, tripName) {
        this.selectedTripId = tripId;

        document.getElementById("tripDetailsSection").hidden = false;
        document.getElementById("selectedTripName").textContent = tripName;

        document.getElementById("tripStatus").innerHTML =
            '<p class="loading">Загрузка статуса...</p>';

        document.getElementById("reliabilityInfo").innerHTML =
            '<p class="loading">Загрузка статистики...</p>';

        await Promise.all([
            this.loadStatus(tripId),
            this.loadReliability(tripId)
        ]);

        document.getElementById("tripDetailsSection").scrollIntoView({
            behavior: "smooth",
            block: "start"
        });
    },

    async loadStatus(tripId) {
        try {
            const status = await Api.getTripStatus(tripId);
            this.renderStatus(status);
        } catch (error) {
            document.getElementById("tripStatus").innerHTML =
                `<p class="error">${this.escapeHtml(error.message)}</p>`;
        }
    },

    renderStatus(status) {
        const container = document.getElementById("tripStatus");

        const fields = [
            ["Маршрут", status.route],
            ["Следующая остановка", status.nextStop],
            ["Время до прибытия", status.etaMinutes != null
                ? `${status.etaMinutes} мин.`
                : "Нет данных"],
            ["Расчётное время прибытия", this.formatDate(status.arrivalTime)],
            ["Требуемое время прибытия", status.requiredArrivalTime],
            ["Задержка", status.delayMinutes != null
                ? `${status.delayMinutes} мин.`
                : "Нет данных"],
            ["Успеет вовремя", status.willArriveOnTime == null
                ? "Нет данных"
                : (status.willArriveOnTime ? "Да" : "Нет")],
            ["Актуальность данных", this.getDataStatus(status.dataStatus)],
            ["Последнее обновление", this.formatDate(status.dataUpdatedAt)]
        ];

        container.innerHTML = fields.map(([label, value]) => `
            <div class="status-item">
                <span class="status-label">${this.escapeHtml(label)}</span>
                <strong>${this.escapeHtml(value ?? "Нет данных")}</strong>
            </div>
        `).join("");
    },

    async loadReliability(tripId) {
        const periodDays = Number(
            document.getElementById("periodDays").value
        ) || 30;

        try {
            const data = await Api.getReliability(tripId, periodDays);
            this.renderReliability(data);
        } catch (error) {
            document.getElementById("reliabilityInfo").innerHTML =
                `<p class="error">${this.escapeHtml(error.message)}</p>`;
        }
    },

    renderReliability(data) {
        const container = document.getElementById("reliabilityInfo");

        const fields = [
            ["Средняя задержка", data.averageDelayMinutes != null
                ? `${data.averageDelayMinutes} мин.`
                : "Нет данных"],
            ["Доля опозданий", data.delayedTripsPercent != null
                ? `${data.delayedTripsPercent}%`
                : "Нет данных"],
            ["Доля отмен", data.cancelledTripsPercent != null
                ? `${data.cancelledTripsPercent}%`
                : "Нет данных"],
            ["Количество поездок", data.tripsCount ?? 0],
            ["Уровень риска", this.getRiskLevel(data.riskLevel)],
            ["Достаточно данных", data.dataSufficient ? "Да" : "Нет"]
        ];

        container.innerHTML = `
            <div class="reliability-grid">
                ${fields.map(([label, value]) => `
                    <div class="reliability-item">
                        <span class="reliability-label">${this.escapeHtml(label)}</span>
                        <strong>${this.escapeHtml(value)}</strong>
                    </div>
                `).join("")}
            </div>
        `;
    },

    getDataStatus(status) {
        const values = {
            current: "Актуальные",
            stale: "Устаревшие",
            unavailable: "Недоступны"
        };

        return values[status] || "Неизвестно";
    },

    getRiskLevel(level) {
        const values = {
            low: "Низкий",
            medium: "Средний",
            high: "Высокий"
        };

        return values[String(level).toLowerCase()] || "Не определён";
    },

    formatDate(value) {
        if (!value) return "Нет данных";

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) return String(value);

        return date.toLocaleString("ru-RU");
    },

    closeDetails() {
        this.selectedTripId = null;
        document.getElementById("tripDetailsSection").hidden = true;
    },

    escapeHtml(value) {
        return String(value ?? "").replace(/[&<>"']/g, char => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        })[char]);
    }
};
