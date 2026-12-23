const Routes = {

    async loadUpdates() {
        const container = document.getElementById("updatesList");

        container.innerHTML = `
            <p class="empty-message">Загрузка обновлений...</p>
        `;

        try {
            const updates = await Api.getTransportUpdates(12);

            console.log("Полученные обновления:", updates);
            console.log("Первое обновление:", updates[0]);

            this.renderUpdates(updates);
        } catch (error) {
            container.innerHTML = `
                <p class="empty-message">
                    Не удалось загрузить обновления:
                    ${this.escapeHtml(error.message)}
                </p>
            `;
        }
    },


renderUpdates(updates) {
    const container = document.getElementById("updatesList");

    if (!Array.isArray(updates) || updates.length === 0) {
        container.innerHTML = `
            <p class="empty-message">
                Пока нет полученных обновлений транспорта
            </p>
        `;
        return;
    }

    container.innerHTML = updates.map(update => {
        const delay = update.delaySeconds == null
            ? null
            : Math.round(update.delaySeconds / 60);

        let delayText;
        let delayClass;

        if (delay === null) {
            delayText = "Нет данных";
            delayClass = "badge-neutral";
        } else if (delay > 0) {
            delayText = `Опоздание: ${delay} мин`;
            delayClass = "badge-warning";
        } else if (delay < 0) {
            delayText = `Раньше на ${Math.abs(delay)} мин`;
            delayClass = "badge-success";
        } else {
            delayText = "По расписанию";
            delayClass = "badge-success";
        }

        return `
            <article class="update-item">

                <div>
                    <div class="update-label">Маршрут</div>
                    <strong>
                        ${this.escapeHtml(
                            update.routeName || update.routeExternalId || "—"
                        )}
                    </strong>
                </div>

                <div>
                    <div class="update-label">Текущая остановка</div>
                    <strong>
                        ${this.escapeHtml(
                            update.stopName || update.stopExternalId || "Не указана"
                        )}
                    </strong>
                </div>

                <div>
                    <div class="update-label">Начальная остановка</div>
                    <strong>
                        ${this.escapeHtml(update.originStopName || "Нет данных")}
                    </strong>
                </div>

                <div>
                    <div class="update-label">Конечная остановка</div>
                    <strong>
                        ${this.escapeHtml(update.destinationStopName || "Нет данных")}
                    </strong>
                </div>

                <div>
                    <div class="update-label">Транспорт</div>
                    <strong>
                        ${this.escapeHtml(
                            update.vehicleExternalId ?? "Не указан источником"
                        )}
                    </strong>
                </div>

                <div>
                    <div class="update-label">Отклонение от расписания</div>
                    <span class="badge ${delayClass}">
                        ${delayText}
                    </span>
                </div>

                <div>
                    <div class="update-label">Тип события</div>
                    <strong>
                        ${this.escapeHtml(this.getEventLabel(update.eventType))}
                    </strong>
                    <div class="update-source">
                        ${this.escapeHtml(this.getSourceLabel(update.source))}
                    </div>
                </div>

                <div>
                    <div class="update-label">Время получения</div>
                    <strong>
                        ${this.formatDate(update.receivedAt ?? update.observedAt)}
                    </strong>
                </div>

            </article>
        `;
    }).join("");
},


    getEventLabel(eventType) {
        const labels = {
            TRIP_UPDATE: "Обновление поездки",
            VEHICLE_POSITION: "Позиция транспорта",
            ALERT: "Транспортное оповещение"
        };

        return labels[eventType] || "Другое событие";
    },

    getSourceLabel(source) {
        const labels = {
            openov: "OpenOV · Нидерланды",
            "mock-transport": "Тестовый источник"
        };

        return labels[source] || source || "Неизвестный источник";
    },

    formatDate(value) {
        if (!value) {
            return "Нет данных";
        }

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return "Неизвестно";
        }

        return date.toLocaleString("ru-RU", {
            day: "2-digit",
            month: "2-digit",
            year: "numeric",
            hour: "2-digit",
            minute: "2-digit"
        });
    },

    escapeHtml(value) {
        return String(value)
            .replaceAll("&", "&amp;")
            .replaceAll("<", "&lt;")
            .replaceAll(">", "&gt;")
            .replaceAll('"', "&quot;")
            .replaceAll("'", "&#039;");
    }
};
