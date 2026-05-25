// Content.js - PhishGuard Chrome Extension
// Connects to Python ML backend for phishing detection

const API_URL = 'http://localhost:5000/api/check';

let lastUrl = location.href;
let deleteButtonPoller = null;

// 1. URL change detection
new MutationObserver(() => {
    const url = location.href;
    if (url !== lastUrl) {
        lastUrl = url;
        handleUrlChange(url);
    }
}).observe(document, { subtree: true, childList: true });

function handleUrlChange(url) {
    removeGuardianBar();
    const isEmailView = /#inbox\/[a-zA-Z0-9]+/.test(url) ||
                        /#sent\/[a-zA-Z0-9]+/.test(url) ||
                        /#spam\/[a-zA-Z0-9]+/.test(url);
    if (isEmailView) waitForEmailBody();
}

// 2. Wait for email body to load
function waitForEmailBody() {
    let attempts = 0;
    const interval = setInterval(() => {
        attempts++;
        const emailBody = document.querySelector('.a3s');

        if (emailBody) {
            clearInterval(interval);
            const emailText = emailBody.innerText;
            checkEmailWithAPI(emailText);
        } else if (attempts > 20) {
            clearInterval(interval);
        }
    }, 500);
}

// 3. Call Python API for phishing detection
async function checkEmailWithAPI(text) {
    // Show loading state
    injectGuardianBar('loading', {
        title: 'Analyzing email...',
        reasons: [{ tag: 'SCANNING', text: 'Checking for phishing patterns...' }]
    });

    try {
        const response = await fetch(API_URL, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ text: text })
        });

        if (!response.ok) {
            throw new Error(`API error: ${response.status}`);
        }

        const result = await response.json();

        // Map API response to UI
        injectGuardianBar(result.risk_level, {
            title: result.title,
            reasons: result.reasons
        });

    } catch (error) {
        console.error('PhishGuard API error:', error);

        // Fallback to basic detection if API is unavailable
        console.warn('PhishGuard: API unavailable, using fallback detection');
        runFallbackDetection(text);
    }
}

// Fallback detection when API is unavailable
function runFallbackDetection(text) {
    const lowerText = text.toLowerCase();

    // Hebrew phishing keywords
    const hebrewDanger = /(הושעה|אימות|פעילות חריגה|ננעל|בסכנת סגירה|פעולה מיידית)/;
    const hebrewWarning = /(עדכן את פרטי|תשלום|חשבונית|כרטיס אשראי)/;

    // English phishing keywords
    const englishDanger = /(account.*(suspend|restrict|unusual)|verify.*(identity|account)|password.*reset)/i;
    const englishWarning = /(urgent|immediately|click here|verify|confirm)/i;

    if (hebrewDanger.test(text) || englishDanger.test(lowerText)) {
        injectGuardianBar('danger', {
            title: 'Phishing Detected: High Risk',
            reasons: [
                { tag: 'OFFLINE', text: 'API unavailable - using local detection' },
                { tag: 'URGENCY', text: 'Suspicious phishing patterns detected' }
            ]
        });
    } else if (hebrewWarning.test(text) || englishWarning.test(lowerText)) {
        injectGuardianBar('warning', {
            title: 'Caution: Suspicious Email',
            reasons: [
                { tag: 'OFFLINE', text: 'API unavailable - using local detection' },
                { tag: 'SENSITIVE', text: 'Email contains suspicious keywords' }
            ]
        });
    } else {
        injectGuardianBar('safe', {
            title: 'Email Appears Safe',
            reasons: [
                { tag: 'OFFLINE', text: 'API unavailable - using local detection' },
                { tag: 'VERIFIED', text: 'No obvious phishing patterns' }
            ]
        });
    }
}

// --- Delete button helpers ---
function findNativeDeleteButton() {
    const selectors = [
        'div[act="10"]',
        '[data-tooltip="מחיקה"]', '[aria-label="מחיקה"]',
        '[data-tooltip="Delete"]', '[aria-label="Delete"]',
        '[data-tooltip*="מחק"]', '[aria-label*="Delete"]'
    ];

    for (let selector of selectors) {
        const buttons = document.querySelectorAll(selector);
        for (let btn of buttons) {
            if (btn.offsetParent !== null && btn.getAttribute('aria-hidden') !== 'true') {
                return btn;
            }
        }
    }
    return null;
}

function triggerGmailDelete() {
    const deleteBtn = findNativeDeleteButton();

    if (deleteBtn) {
        console.log("PhishGuard: Clicking native delete button...");
        deleteBtn.focus();

        const events = ['mousedown', 'mouseup', 'click'];
        events.forEach(eventType => {
            const event = new MouseEvent(eventType, { bubbles: true, cancelable: true, view: window });
            deleteBtn.dispatchEvent(event);
        });

        removeGuardianBar();
    } else {
        console.warn("PhishGuard: Icon not found, trying shortcut '#'");
        const keyEvent = new KeyboardEvent('keydown', {
            key: '#', code: 'Digit3', keyCode: 51, which: 51,
            bubbles: true, cancelable: true, shiftKey: true
        });
        document.dispatchEvent(keyEvent);
        setTimeout(removeGuardianBar, 200);
    }
}

// 4. Inject the Guardian Bar UI
function injectGuardianBar(status, data) {
    removeGuardianBar();

    const emailContainer = document.querySelector('.nH .h7');
    const targetLocation = emailContainer ?
        (emailContainer.querySelector('.gE') || emailContainer.querySelector('.a3s')) : null;

    if (!targetLocation) return;

    const bar = document.createElement('div');
    bar.id = 'pg-guardian-bar';
    bar.className = `pg-${status}`;
    const icon = getIcon(status);

    bar.innerHTML = `
        <div class="pg-header">
            <div class="pg-title">
                <span style="font-size: 18px;">${icon}</span>
                <span>${data.title}</span>
            </div>
            <div>
                ${status === 'danger' ?
                    `<button class="pg-btn pg-btn-delete" id="pg-real-delete-btn" style="display: none;">DELETE EMAIL</button>`
                    : ''}
                <button class="pg-btn pg-btn-details" id="pg-toggle-btn">Why? ▼</button>
            </div>
        </div>
        <div class="pg-drawer" id="pg-drawer">
            <div class="pg-content">
                ${data.reasons.map(r => `<div class="pg-reason"><span class="pg-tag">${r.tag}</span> ${r.text}</div>`).join('')}
            </div>
        </div>
    `;

    targetLocation.parentNode.insertBefore(bar, targetLocation);

    // Delete button logic
    const myDeleteBtn = bar.querySelector('#pg-real-delete-btn');
    if (myDeleteBtn) {
        myDeleteBtn.addEventListener('click', triggerGmailDelete);

        if (deleteButtonPoller) clearInterval(deleteButtonPoller);

        deleteButtonPoller = setInterval(() => {
            const nativeBtn = findNativeDeleteButton();
            if (nativeBtn) {
                myDeleteBtn.style.display = 'inline-block';
                console.log("PhishGuard: Native delete button detected. Showing UI button.");
                clearInterval(deleteButtonPoller);
            }
        }, 500);
    }

    // Toggle details drawer
    bar.querySelector('#pg-toggle-btn').addEventListener('click', function () {
        const drawer = bar.querySelector('#pg-drawer');
        drawer.classList.toggle('open');
        this.innerText = drawer.classList.contains('open') ? 'Close ▲' : 'Why? ▼';
    });
}

function removeGuardianBar() {
    const existing = document.getElementById('pg-guardian-bar');
    if (existing) existing.remove();
    if (deleteButtonPoller) clearInterval(deleteButtonPoller);
}

function getIcon(status) {
    if (status === 'safe') return '✅';
    if (status === 'warning') return '⚠️';
    if (status === 'danger') return '⛔';
    if (status === 'loading') return '🔄';
    return '🛡️';
}