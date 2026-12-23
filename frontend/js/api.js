
const API_BASE_URL = "http://localhost:8080";

const Api = {
    credentials: null,
    currentUser: null,

    setCredentials(email, password) {
        this.credentials = btoa(
            new TextEncoder()
                .encode(`${email}:${password}`)
                .reduce((data, byte) => data + String.fromCharCode(byte), "")
        );
    },

    clearCredentials() {
        this.credentials = null;
        this.currentUser = null;
    },

    async request(path, options = {}) {
        if (!this.credentials) {
            throw new Error("Необходимо авторизоваться");
        }

        const headers = {
            "Authorization": `Basic ${this.credentials}`,
            ...options.headers
        };

        if (options.body) {
            headers["Content-Type"] = "application/json";
        }

        let response;

        try {
            response = await fetch(`${API_BASE_URL}${path}`, {
                ...options,
                headers
            });
        } catch (error) {
            throw new Error(
                "Не удалось подключиться к серверу. Проверьте, запущен ли backend."
            );
        }

        if (response.status === 401) {
            this.clearCredentials();
            throw new Error("Неверный логин или пароль");
        }

        if (response.status === 403) {
            throw new Error("Доступ запрещён");
        }

        if (!response.ok) {
            let message = `Ошибка сервера: ${response.status}`;

            try {
                const errorData = await response.json();

                if (errorData.message) {
                    message = errorData.message;
                } else if (errorData.detail) {
                    message = errorData.detail;
                } else if (errorData.title) {
                    message = errorData.title;
                }
            } catch {
                // Сервер мог вернуть ответ без JSON.
            }

            throw new Error(message);
        }

        if (response.status === 204) {
            return null;
        }

        const contentType = response.headers.get("content-type") || "";

        if (contentType.includes("application/json")) {
            return response.json();
        }

        return null;
    },

    async login(email, password) {
        this.setCredentials(email, password);

        try {
            await this.request("/api/trips");

            this.currentUser = email;
            return true;
        } catch (error) {
            this.clearCredentials();
            throw error;
        }
    },

    async getTrips() {
        return this.request("/api/trips");
    },

    async createTrip(trip) {
        return this.request("/api/trips", {
            method: "POST",
            body: JSON.stringify(trip)
        });
    },

    async deleteTrip(tripId) {
        return this.request(`/api/trips/${tripId}`, {
            method: "DELETE"
        });
    },

    async getTripStatus(tripId) {
        return this.request(`/api/trips/${tripId}/status`);
    },

    async getReliability(tripId, periodDays = 30) {
        return this.request(
            `/api/trips/${tripId}/reliability?periodDays=${periodDays}`
        );
    },

    async getTransportUpdates(limit = 50) {
        return this.request(`/api/transport/updates?limit=${limit}`);
    }
};
