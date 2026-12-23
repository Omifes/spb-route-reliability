const App = {

    async init() {
        this.bindEvents();

        document.getElementById("connectionStatus").textContent =
            "Ожидание авторизации";
    },

    bindEvents() {
        document.getElementById("loginForm").addEventListener(
            "submit",
            event => this.handleLogin(event)
        );

        document.getElementById("logoutButton").addEventListener(
            "click",
            () => this.logout()
        );

        document.getElementById("showTripFormButton").addEventListener(
            "click",
            () => this.toggleTripForm(true)
        );

        document.getElementById("cancelTripFormButton").addEventListener(
            "click",
            () => this.toggleTripForm(false)
        );

        document.getElementById("tripForm").addEventListener(
            "submit",
            event => this.handleCreateTrip(event)
        );

        document.getElementById("tripsList").addEventListener(
            "click",
            event => this.handleTripAction(event)
        );

        document.getElementById("closeDetailsButton").addEventListener(
            "click",
            () => Trips.closeDetails()
        );

        document.getElementById("periodDays").addEventListener(
            "change",
            () => {
                if (Trips.selectedTripId !== null) {
                    Trips.loadReliability(Trips.selectedTripId);
                }
            }
        );

        document.getElementById("refreshButton").addEventListener(
            "click",
            () => this.refreshData()
        );
    },

    async handleLogin(event) {
        event.preventDefault();

        const email = document.getElementById("email").value.trim();
        const password = document.getElementById("password").value;

        const button = event.submitter;
        button.disabled = true;
        button.textContent = "Подключение...";

        try {
            await Api.login(email, password);

            document.getElementById("loginSection").hidden = true;
            document.getElementById("dashboardSection").hidden = false;
            document.getElementById("logoutButton").hidden = false;
            document.getElementById("profileMenu").hidden = false;

            this.updateProfile();

            document.getElementById("connectionStatus").textContent =
                "Подключено к серверу";

            this.showNotification("Авторизация успешна", "success");

            await this.refreshData();

        } catch (error) {
            Api.clearCredentials();
            document.getElementById("profileMenu").hidden = true;
            document.getElementById("logoutButton").hidden = true;
            this.showNotification(error.message, "error");

        } finally {
            button.disabled = false;
            button.textContent = "Войти";
        }
    },

    logout() {
        Api.clearCredentials();
        Trips.selectedTripId = null;
        document.getElementById("profileMenu").hidden = true;
        document.getElementById("profileEmail").textContent = "—";

        document.getElementById("loginSection").hidden = false;
        document.getElementById("dashboardSection").hidden = true;
        document.getElementById("logoutButton").hidden = true;

        document.getElementById("password").value = "";

        document.getElementById("connectionStatus").textContent =
            "Не подключено";

        this.toggleTripForm(false);
        Trips.closeDetails();

        this.showNotification("Вы вышли из системы", "success");
    },

    updateProfile() {
    document.getElementById("profileEmail").textContent =
        Api.currentUser || "Неизвестный пользователь";
    },

    async refreshData() {
        const button = document.getElementById("refreshButton");

        button.disabled = true;
        button.textContent = "Обновление...";

        try {
            await Promise.all([
                Trips.loadTrips(),
                Routes.loadUpdates()
            ]);

            if (Trips.selectedTripId !== null) {
                await Promise.all([
                    Trips.loadStatus(Trips.selectedTripId),
                    Trips.loadReliability(Trips.selectedTripId)
                ]);
            }

            document.getElementById("connectionStatus").textContent =
                "Подключено к серверу";

        } finally {
            button.disabled = false;
            button.textContent = "Обновить данные";
        }
    },

    async handleCreateTrip(event) {
        event.preventDefault();

        const trip = {
            name: document.getElementById("tripName").value.trim(),
            routeId: document.getElementById("routeId").value.trim(),
            fromStopId: document.getElementById("fromStopId").value.trim(),
            toStopId: document.getElementById("toStopId").value.trim(),
            requiredArrivalTime:
                document.getElementById("requiredArrivalTime").value
        };

        if (trip.fromStopId === trip.toStopId) {
            this.showNotification(
                "Начальная и конечная остановки должны различаться",
                "error"
            );
            return;
        }

        await Trips.createTrip(trip);
    },

    handleTripAction(event) {
        const button = event.target.closest("button[data-action]");

        if (!button) {
            return;
        }

        const tripId = button.dataset.id;
        const action = button.dataset.action;

        if (action === "details") {
            const card = button.closest(".trip-card");
            const tripName = card.querySelector("h3").textContent;

            Trips.showDetails(tripId, tripName);
        }

        if (action === "delete") {
            Trips.deleteTrip(tripId);
        }
    },

    toggleTripForm(show) {
        const section = document.getElementById("tripFormSection");

        section.hidden = !show;

        if (show) {
            section.scrollIntoView({
                behavior: "smooth",
                block: "start"
            });
        }
    },

    showNotification(message, type = "success") {
        const notification = document.getElementById("notification");

        notification.textContent = message;
        notification.className = `notification ${type}`;
        notification.hidden = false;

        clearTimeout(this.notificationTimer);

        this.notificationTimer = setTimeout(() => {
            notification.hidden = true;
        }, 5000);
    }
};

document.addEventListener("DOMContentLoaded", () => App.init());
