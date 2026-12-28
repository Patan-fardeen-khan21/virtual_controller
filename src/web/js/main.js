// GestureFlow Browser Application Controller

const loginView = document.getElementById("loginView");
const dashboardView = document.getElementById("dashboardView");
const loginForm = document.getElementById("loginForm");
const loginError = document.getElementById("loginError");
const statusBadge = document.getElementById("statusBadge");
const sessionMeta = document.getElementById("sessionMeta");
const logoutBtn = document.getElementById("logoutBtn");
const rescanBtn = document.getElementById("rescanBtn");

const scanBanner = document.getElementById("scanBanner");
const scanPct = document.getElementById("scanPct");
const scanBar = document.getElementById("scanBar");
const lockBanner = document.getElementById("lockBanner");
const cameraFeed = document.getElementById("cameraFeed");
const cameraPlaceholder = document.getElementById("cameraPlaceholder");
const camStatePill = document.getElementById("camStatePill");
const armedPill = document.getElementById("armedPill");
const micPill = document.getElementById("micPill");

const statHand = document.getElementById("statHand");
const statGesture = document.getElementById("statGesture");
const statAction = document.getElementById("statAction");
const statReloads = document.getElementById("statReloads");
const tamperLog = document.getElementById("tamperLog");

const authModal = document.getElementById("authModal");
const modalTitle = document.getElementById("modalTitle");
const modalDesc = document.getElementById("modalDesc");
const modalPassword = document.getElementById("modalPassword");
const modalError = document.getElementById("modalError");
const modalCancel = document.getElementById("modalCancel");
const modalConfirm = document.getElementById("modalConfirm");

let modalAction = null; // "logout" or "rescan"
let pollTimer = null;

// Chat bindings
document.getElementById("userInputButton").addEventListener("click", getUserInput, false);
document.getElementById("userInput").addEventListener("keyup", function (event) {
    if (event.keyCode === 13) {
        event.preventDefault();
        getUserInput();
    }
});

document.querySelectorAll(".chip").forEach((btn) => {
    btn.addEventListener("click", () => {
        const cmd = btn.getAttribute("data-cmd");
        if (cmd) {
            eel.getUserInput(cmd);
        }
    });
});

eel.expose(addUserMsg);
eel.expose(addAppMsg);

function addUserMsg(msg) {
    const element = document.getElementById("messages");
    const div = document.createElement("div");
    div.className = "message from";
    div.textContent = msg;
    element.appendChild(div);
    element.scrollTop = element.scrollHeight;
}

function addAppMsg(msg) {
    const element = document.getElementById("messages");
    const div = document.createElement("div");
    div.className = "message to";
    // Preserve controlled <br> formatting from file list replies
    if (typeof msg === "string" && msg.includes("<br>")) {
        div.innerHTML = msg;
    } else {
        div.textContent = msg;
    }
    element.appendChild(div);
    element.scrollTop = element.scrollHeight;
}

function getUserInput() {
    const element = document.getElementById("userInput");
    const msg = element.value.trim();
    if (msg.length !== 0) {
        element.value = "";
        eel.getUserInput(msg);
    }
}

// Login flow
loginForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    loginError.classList.add("hidden");
    const username = document.getElementById("loginUsername").value;
    const password = document.getElementById("loginPassword").value;
    const res = await eel.loginUser(username, password)();
    if (!res.ok) {
        loginError.textContent = res.msg;
        loginError.classList.remove("hidden");
        return;
    }
    document.getElementById("loginPassword").value = "";
    renderDashboard(res.session, null, true);
});

// Modal helpers for Logout and Re-scan
function openAuthModal(action) {
    modalAction = action;
    modalError.classList.add("hidden");
    modalPassword.value = "";
    if (action === "logout") {
        modalTitle.textContent = "End Locked Session (Logout)";
        modalDesc.textContent = "Enter your account password to stop hand tracking and log out.";
    } else {
        modalTitle.textContent = "Re-scan Primary Hand";
        modalDesc.textContent = "Enter your account password to reset and scan your primary hand again.";
    }
    authModal.classList.remove("hidden");
    modalPassword.focus();
}

logoutBtn.addEventListener("click", () => openAuthModal("logout"));
rescanBtn.addEventListener("click", () => openAuthModal("rescan"));
modalCancel.addEventListener("click", () => authModal.classList.add("hidden"));

modalConfirm.addEventListener("click", async () => {
    const pwd = modalPassword.value;
    const res = modalAction === "logout"
        ? await eel.logoutUser(pwd)()
        : await eel.rescanHand(pwd)();

    if (!res.ok) {
        modalError.textContent = res.msg;
        modalError.classList.remove("hidden");
        return;
    }
    authModal.classList.add("hidden");
    renderDashboard(res.session, null, true);
});

function renderDashboard(session, live, micAvailable) {
    if (!session || session.state === "LOGGED_OUT") {
        loginView.classList.remove("hidden");
        dashboardView.classList.add("hidden");
        logoutBtn.classList.add("hidden");
        rescanBtn.classList.add("hidden");
        sessionMeta.textContent = "";
        statusBadge.className = "badge badge-idle";
        statusBadge.textContent = "LOGGED OUT";
        cameraFeed.style.display = "none";
        cameraPlaceholder.style.display = "block";
        return;
    }

    loginView.classList.add("hidden");
    dashboardView.classList.remove("hidden");
    logoutBtn.classList.remove("hidden");
    rescanBtn.classList.remove("hidden");
    sessionMeta.textContent = `${session.display_name} (${session.role}) • ID: ${session.session_id}`;

    if (session.state === "SCANNING") {
        statusBadge.className = "badge badge-scan";
        statusBadge.textContent = "SCANNING PRIMARY HAND";
        scanBanner.classList.remove("hidden");
        lockBanner.classList.add("hidden");
        scanPct.textContent = `${session.scan_progress}%`;
        scanBar.style.width = `${session.scan_progress}%`;
    } else if (session.state === "LOCKED") {
        statusBadge.className = "badge badge-locked";
        statusBadge.textContent = "LOCKED (UNAUTHORIZED HAND)";
        scanBanner.classList.add("hidden");
        lockBanner.classList.remove("hidden");
    } else {
        statusBadge.className = "badge badge-active";
        statusBadge.textContent = "HAND LOCKED (AUTHORIZED)";
        scanBanner.classList.add("hidden");
        lockBanner.classList.add("hidden");
    }

    statHand.textContent = session.enrolled_handedness || "Scanning...";
    statReloads.textContent = String(session.reload_count || 0);
    micPill.textContent = micAvailable ? "Mic: Ready" : "Mic: Chat Only";

    if (live) {
        camStatePill.textContent = live.running ? "Camera: Live" : "Camera: Off";
        statGesture.textContent = live.gesture || "NONE";
        statAction.textContent = live.action || "Idle";

        if (live.armed) {
            armedPill.textContent = "Clicks: ARMED";
            armedPill.classList.add("pill-armed");
        } else {
            armedPill.textContent = "Clicks: OFF";
            armedPill.classList.remove("pill-armed");
        }

        if (live.frame_b64) {
            cameraFeed.src = "data:image/jpeg;base64," + live.frame_b64;
            cameraFeed.style.display = "block";
            cameraPlaceholder.style.display = "none";
        }

        document.querySelectorAll("#gestureGuideList li").forEach((li) => {
            if (li.getAttribute("data-gesture") === live.gesture) {
                li.classList.add("active-gesture");
            } else {
                li.classList.remove("active-gesture");
            }
        });
    }

    // Render security audit log
    tamperLog.innerHTML = "";
    (session.tamper_events || []).forEach((ev) => {
        const row = document.createElement("div");
        const isAlert = ev.kind === "UNAUTHORIZED_HAND" || ev.kind === "LOGOUT_DENIED";
        row.className = "log-entry " + (isAlert ? "log-alert" : "log-ok");
        row.textContent = `[${ev.time}] ${ev.message}`;
        tamperLog.appendChild(row);
    });
}

async function pollState() {
    try {
        const data = await eel.getDashboardState()();
        renderDashboard(data.session, data.live, data.mic_available);
    } catch (err) {
        // Ignore transient startup disconnects
    } finally {
        pollTimer = setTimeout(pollState, 90);
    }
}

window.addEventListener("load", () => {
    pollState();
});
