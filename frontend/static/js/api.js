/**
 * EV Charging Scheduling System - API Service Helper
 * Lightweight vanilla JavaScript abstraction communicating with Flask REST endpoints.
 */

const API_BASE = "";

const ApiService = {
    /**
     * GET /api/health - Basic Flask server health check
     */
    async checkHealth() {
        const res = await fetch(`${API_BASE}/api/health`);
        return await res.json();
    },

    /**
     * GET /api/db-check - MySQL connectivity test
     */
    async checkDatabase() {
        const res = await fetch(`${API_BASE}/api/db-check`);
        return await res.json();
    },

    /**
     * POST /api/auth/register - User registration (Phase 5)
     */
    async registerUser(userData) {
        const res = await fetch(`${API_BASE}/api/auth/register`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(userData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Registration failed.");
        return data;
    },

    /**
     * POST /api/auth/login - User authentication (Phase 5)
     */
    async loginUser(credentials) {
        const res = await fetch(`${API_BASE}/api/auth/login`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(credentials)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Login failed.");
        return data;
    },

    /**
     * POST /api/auth/logout - End active user session (Phase 5)
     */
    async logoutUser() {
        const res = await fetch(`${API_BASE}/api/auth/logout`, {
            method: "POST"
        });
        return await res.json();
    },

    /**
     * GET /api/auth/me - Current user profile (Phase 5)
     */
    async getMe() {
        const res = await fetch(`${API_BASE}/api/auth/me`);
        if (!res.ok) return null;
        return await res.json();
    },

    /**
     * PUT /api/auth/profile - Update user profile details (phone, full_name)
     */
    async updateProfile(profileData = {}) {
        const res = await fetch(`${API_BASE}/api/auth/profile`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(profileData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to update profile.");
        return data;
    },

    /**
     * POST /api/vehicles - Register new EV (Phase 5)
     */
    async registerVehicle(vehicleData) {
        const res = await fetch(`${API_BASE}/api/vehicles`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(vehicleData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Vehicle registration failed.");
        return data;
    },

    /**
     * GET /api/vehicles - Fetch registered EVs (Phase 5)
     */
    async getVehicles(all = false) {
        const url = all ? `${API_BASE}/api/vehicles?all=true` : `${API_BASE}/api/vehicles`;
        const res = await fetch(url);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch vehicles.");
        return data;
    },

    /**
     * PATCH /api/vehicles/<id>/status - Activate or deactivate a vehicle
     */
    async setVehicleActive(vehicleId, isActive) {
        const res = await fetch(`${API_BASE}/api/vehicles/${vehicleId}/status`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ is_active: isActive })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to update vehicle status.");
        return data;
    },

    /**
     * GET /api/stations - Fetch all charging stations with live metrics (Phase 6)
     */
    async getStations() {
        const res = await fetch(`${API_BASE}/api/stations`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch stations.");
        return data;
    },

    /**
     * GET /api/stations/nearby - Find nearby stations using Dijkstra's Algorithm
     */
    async getNearbyStations(lat, lng) {
        const res = await fetch(`${API_BASE}/api/stations/nearby?lat=${encodeURIComponent(lat)}&lng=${encodeURIComponent(lng)}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to compute nearby stations.");
        return data;
    },

    /**
     * GET /api/stations/<id> - Fetch station by ID (Phase 6)
     */
    async getStationById(stationId) {
        const res = await fetch(`${API_BASE}/api/stations/${stationId}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch station.");
        return data;
    },

    /**
     * POST /api/stations - Create station (Admin only, Phase 6)
     */
    async createStation(stationData) {
        const res = await fetch(`${API_BASE}/api/stations`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(stationData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to create station.");
        return data;
    },

    /**
     * PUT /api/stations/<id> - Update station details (Admin only, Phase 6)
     */
    async updateStation(stationId, stationData) {
        const res = await fetch(`${API_BASE}/api/stations/${stationId}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(stationData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to update station.");
        return data;
    },

    /**
     * GET /api/chargers - Fetch chargers with optional filters (Phase 6)
     */
    async getChargers(params = {}) {
        const search = new URLSearchParams(params).toString();
        const url = search ? `${API_BASE}/api/chargers?${search}` : `${API_BASE}/api/chargers`;
        const res = await fetch(url);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch chargers.");
        return data;
    },

    /**
     * GET /api/chargers/<id> - Fetch single charger (Phase 6)
     */
    async getChargerById(chargerId) {
        const res = await fetch(`${API_BASE}/api/chargers/${chargerId}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch charger.");
        return data;
    },

    /**
     * POST /api/chargers - Create charger (Admin only, Phase 6)
     */
    async createCharger(chargerData) {
        const res = await fetch(`${API_BASE}/api/chargers`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(chargerData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to create charger.");
        return data;
    },

    /**
     * PUT /api/chargers/<id> - Update charger or change status (Admin only, Phase 6)
     */
    async updateCharger(chargerId, chargerData) {
        const res = await fetch(`${API_BASE}/api/chargers/${chargerId}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(chargerData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to update charger.");
        return data;
    },

    /**
     * GET /api/stations/<id>/chargers - Fetch chargers for station (Phase 6)
     */
    async getStationChargers(stationId) {
        const res = await fetch(`${API_BASE}/api/stations/${stationId}/chargers`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch station chargers.");
        return data;
    },

    /**
     * POST /api/queue - Enqueue request into FIFO Priority Queue (Phase 7)
     */
    async enqueueRequest(queueData) {
        const res = await fetch(`${API_BASE}/api/queue`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(queueData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to join waiting queue.");
        return data;
    },

    /**
     * GET /api/queue - Retrieve ordered waiting queue (Phase 7)
     */
    async getQueue(stationId = null) {
        const url = stationId ? `${API_BASE}/api/queue?station_id=${stationId}` : `${API_BASE}/api/queue`;
        const res = await fetch(url);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch waiting queue.");
        return data;
    },

    /**
     * GET /api/queue/<id> - Retrieve single queue entry (Phase 7)
     */
    async getQueueEntry(queueId) {
        const res = await fetch(`${API_BASE}/api/queue/${queueId}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch queue entry.");
        return data;
    },

    /**
     * DELETE /api/queue/<id> - Cancel waiting queue entry (Phase 7)
     */
    async cancelQueueEntry(queueId) {
        const res = await fetch(`${API_BASE}/api/queue/${queueId}`, {
            method: "DELETE"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to cancel queue request.");
        return data;
    },

    /**
     * GET /api/queue/position/<id> - Get current position metrics (Phase 7)
     */
    async getQueuePosition(queueId) {
        const res = await fetch(`${API_BASE}/api/queue/position/${queueId}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch position.");
        return data;
    },

    /**
     * POST /api/queue/process-next - Process next candidate (Admin only, Phase 7)
     */
    async processNextQueue(stationId = null) {
        const res = await fetch(`${API_BASE}/api/queue/process-next`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(stationId ? { station_id: stationId } : {})
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to process next queue item.");
        return data;
    },

    /**
     * POST /api/schedule & POST /schedule - Engine 1 Greedy Charger Allocation (Phase 8)
     */
    async scheduleSlot(scheduleData = {}) {
        const res = await fetch(`${API_BASE}/api/schedule`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(scheduleData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to execute greedy allocation.");
        return data;
    },

    /**
     * GET /api/allocation/available-chargers - Find feasible chargers (Phase 8)
     */
    async getAvailableChargers(stationId, vehicleId = null) {
        let url = `${API_BASE}/api/allocation/available-chargers?station_id=${stationId}`;
        if (vehicleId) url += `&vehicle_id=${vehicleId}`;
        const res = await fetch(url);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch available chargers.");
        return data;
    },

    /**
     * GET /api/bookings - Fetch user or admin bookings (Phase 8)
     */
    async getBookings(params = {}) {
        const search = new URLSearchParams(params).toString();
        const url = search ? `${API_BASE}/api/bookings?${search}` : `${API_BASE}/api/bookings`;
        const res = await fetch(url);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch bookings.");
        return data;
    },

    /**
     * GET /api/bookings/<id> - Fetch single booking (Phase 8)
     */
    async getBookingById(bookingId) {
        const res = await fetch(`${API_BASE}/api/bookings/${bookingId}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch booking.");
        return data;
    },

    /**
     * POST /api/bookings - Engine 2 DBMS Booking Creation & Double Booking Prevention (Phase 9)
     */
    async createBooking(bookingData) {
        const res = await fetch(`${API_BASE}/api/bookings`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(bookingData)
        });
        const data = await res.json();
        if (!res.ok) {
            const err = new Error(data.message || "Failed to create booking.");
            err.status = res.status;
            err.conflictDetails = data.conflict_details;
            throw err;
        }
        return data;
    },

    /**
     * PUT /api/bookings/<id>/status - Transition booking status (Phase 9)
     */
    async updateBookingStatus(bookingId, status, notes = null) {
        const res = await fetch(`${API_BASE}/api/bookings/${bookingId}/status`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ status, notes })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to update booking status.");
        return data;
    },

    /**
     * POST /api/bookings/<id>/cancel - Cancel booking (Phase 9)
     */
    async cancelBooking(bookingId, reason = null) {
        const res = await fetch(`${API_BASE}/api/bookings/${bookingId}/cancel`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ reason })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to cancel booking.");
        return data;
    },

    /**
     * POST /api/bookings/<id>/confirm - Manually confirm a PENDING booking (Admin only)
     */
    async confirmBooking(bookingId, notes = null) {
        const res = await fetch(`${API_BASE}/api/bookings/${bookingId}/confirm`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ notes })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to confirm booking.");
        return data;
    },

    /**
     * POST /api/bookings/check-overlap - Real-time overlap collision test (Phase 9)
     */
    async checkBookingOverlap(checkData) {
        const res = await fetch(`${API_BASE}/api/bookings/check-overlap`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(checkData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to test slot overlap.");
        return data;
    },

    /**
     * GET /api/conflicts & GET /conflicts - Engine 4 Conflict & Fault Monitor (Phase 10)
     */
    async getConflicts() {
        const res = await fetch(`${API_BASE}/api/conflicts`, {
            headers: { "Accept": "application/json" }
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch conflict report.");
        return data;
    },

    /**
     * GET /api/conflicts/summary - Conflict summary KPIs (Phase 10)
     */
    async getConflictsSummary() {
        const res = await fetch(`${API_BASE}/api/conflicts/summary`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch conflicts summary.");
        return data;
    },

    /**
     * GET /api/conflicts/audit-logs - Conflict logs from audit_logs (Phase 10)
     */
    async getConflictAuditLogs(limit = 20) {
        const res = await fetch(`${API_BASE}/api/conflicts/audit-logs?limit=${limit}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch conflict audit logs.");
        return data;
    },

    /**
     * POST /api/conflicts/simulate-fault - Admin fault simulation (Phase 10)
     */
    async simulateFault(faultData) {
        const res = await fetch(`${API_BASE}/api/conflicts/simulate-fault`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(faultData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Fault simulation failed.");
        return data;
    },

    /**
     * POST /api/conflicts/resolve-fault - Admin restore faulty charger (Phase 10)
     */
    async resolveFault(chargerId) {
        const res = await fetch(`${API_BASE}/api/conflicts/resolve-fault`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ charger_id: chargerId })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to resolve charger fault.");
        return data;
    },

    /**
     * POST /api/conflicts/simulate-overload - Admin simulate grid overload (Phase 10)
     */
    async simulateOverload(overloadData) {
        const res = await fetch(`${API_BASE}/api/conflicts/simulate-overload`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(overloadData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Grid overload simulation failed.");
        return data;
    },

    /**
     * POST /api/conflicts/resolve-overload - Admin restore grid load (Phase 10)
     */
    async resolveOverload(stationId, targetLoadKw = 0.0) {
        const res = await fetch(`${API_BASE}/api/conflicts/resolve-overload`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ station_id: stationId, target_load_kw: targetLoadKw })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to restore grid load.");
        return data;
    },

    /**
     * GET /api/recovery/candidates - Disrupted bookings needing recovery (Phase 11)
     */
    async getRecoveryCandidates(stationId = null, chargerId = null) {
        let url = `${API_BASE}/api/recovery/candidates`;
        const params = [];
        if (stationId) params.push(`station_id=${stationId}`);
        if (chargerId) params.push(`charger_id=${chargerId}`);
        if (params.length > 0) url += `?${params.join("&")}`;

        const res = await fetch(url);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch recovery candidates.");
        return data;
    },

    /**
     * POST /api/recovery/run - Execute automatic recovery pipeline (Phase 11)
     */
    async runAutoRecovery(recoveryData = {}) {
        const res = await fetch(`${API_BASE}/api/recovery/run`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(recoveryData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Auto-recovery failed.");
        return data;
    },

    /**
     * POST /api/recovery/reschedule/<id> - Targeted single booking recovery (Phase 11)
     */
    async rescheduleSingleBooking(bookingId) {
        const res = await fetch(`${API_BASE}/api/recovery/reschedule/${bookingId}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" }
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Targeted rescheduling failed.");
        return data;
    },

    /**
     * GET /api/recovery/history - Recent auto-recovery events from audit logs (Phase 11)
     */
    async getRecoveryHistory(limit = 20) {
        const res = await fetch(`${API_BASE}/api/recovery/history?limit=${limit}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch recovery history.");
        return data;
    },

    /**
     * GET /api/dashboard/admin - Unified Admin Dashboard telemetry (Phase 12)
     */
    async getAdminDashboard() {
        const res = await fetch(`${API_BASE}/api/dashboard/admin`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch admin dashboard telemetry.");
        return data;
    },

    /**
     * GET /api/dashboard/user - Personalized EV Driver Dashboard telemetry (Phase 12)
     */
    async getUserDashboard() {
        const res = await fetch(`${API_BASE}/api/dashboard/user`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.message || "Failed to fetch user dashboard telemetry.");
        return data;
    }
};

window.ApiService = ApiService;
