/**
 * ATLAS — Standalone Web Console JavaScript
 * Pure DOM implementation with zero inline scripts and zero innerHTML (strict CSP compliant).
 */

document.addEventListener('DOMContentLoaded', () => {
    // ── Tab Switching ─────────────────────────────────────────────────────────
    const tabs = ['dashboard', 'changes', 'simulator', 'chaos', 'passports', 'governance'];

    function showTab(tabId) {
        tabs.forEach(t => {
            const el = document.getElementById('tab-' + t);
            const nav = document.getElementById('nav-' + t);
            if (el) el.classList.add('hidden');
            if (nav) nav.classList.remove('atlas-nav-active');
        });

        const activeEl = document.getElementById('tab-' + tabId);
        const activeNav = document.getElementById('nav-' + tabId);
        if (activeEl) activeEl.classList.remove('hidden');
        if (activeNav) activeNav.classList.add('atlas-nav-active');

        if (tabId === 'dashboard') {
            refreshDashboardStats();
        } else if (tabId === 'passports') {
            loadPassportDetails();
        }
    }

    tabs.forEach(t => {
        const nav = document.getElementById('nav-' + t);
        if (nav) {
            nav.addEventListener('click', (e) => {
                e.preventDefault();
                showTab(t);
            });
        }
    });

    // ── Live Dashboard Refresh ───────────────────────────────────────────────
    async function refreshDashboardStats() {
        try {
            const res = await fetch('/api/v1/dashboard/stats?include_demo=false');
            if (res.ok) {
                const data = await res.json();
                const statChanges = document.getElementById('stat-changes');
                const statExperiments = document.getElementById('stat-experiments');
                if (statChanges) statChanges.textContent = data.total_changes.toString();
                if (statExperiments) statExperiments.textContent = data.active_experiments.toString();
            }
        } catch (err) {
            console.error('Failed to refresh dashboard stats', err);
        }
    }

    // ── Passport Operations ──────────────────────────────────────────────────
    async function loadPassportDetails() {
        try {
            const res = await fetch('/api/v1/passports/');
            if (res.ok) {
                const data = await res.json();
                if (Array.isArray(data) && data.length > 0) {
                    const p = data[0];
                    const numEl = document.getElementById('c-pass-num');
                    const hashEl = document.getElementById('c-pass-hash');
                    const sigEl = document.getElementById('c-pass-sig');
                    const statEl = document.getElementById('c-pass-status');
                    if (numEl) numEl.textContent = p.passport_number;
                    if (hashEl) hashEl.textContent = p.content_hash;
                    if (sigEl) sigEl.textContent = p.signature || 'Unsigned';
                    if (statEl) statEl.textContent = (p.status || 'DRAFT').toUpperCase();
                    window.currentPassportId = p.id;
                }
            }
        } catch (e) {
            console.error('Failed to load passport details', e);
        }
    }

    const btnVerifyPassport = document.getElementById('btn-verify-passport');
    if (btnVerifyPassport) {
        btnVerifyPassport.addEventListener('click', async () => {
            const passportId = window.currentPassportId;
            if (!passportId) {
                alert('No active passport found to verify.');
                return;
            }
            try {
                const res = await fetch(`/api/v1/passports/${passportId}/verify`);
                const data = await res.json();
                const out = document.getElementById('verify-output');
                if (out) {
                    out.classList.remove('hidden');
                    while (out.firstChild) out.removeChild(out.firstChild);

                    const strong = document.createElement('strong');
                    strong.textContent = data.is_valid ? 'Verified: Authentic and unaltered.' : 'INTEGRITY VIOLATION!';
                    out.appendChild(strong);

                    const br = document.createElement('br');
                    out.appendChild(br);

                    const span = document.createElement('span');
                    span.className = 'text-[10px] font-mono text-gray-400';
                    span.textContent = `Digest: ${data.content_hash} (Valid: ${data.is_valid})`;
                    out.appendChild(span);
                }
            } catch (e) {
                alert('Verification request completed with error: ' + e);
            }
        });
    }

    // ── Plan Submission ──────────────────────────────────────────────────────
    const btnSubmitPlan = document.getElementById('btn-submit-plan');
    if (btnSubmitPlan) {
        btnSubmitPlan.addEventListener('click', async () => {
            const titleInput = document.getElementById('input-plan-title');
            const jsonInput = document.getElementById('input-plan-json');
            const title = titleInput ? titleInput.value : 'Change Plan';

            let planJson;
            try {
                planJson = JSON.parse(jsonInput ? jsonInput.value : '{}');
            } catch (e) {
                alert('Invalid JSON in Terraform Plan field');
                return;
            }

            try {
                const res = await fetch('/api/v1/changes/', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ title, terraform_plan: planJson, force_reanalysis: false }),
                });

                if (res.ok) {
                    const data = await res.json();
                    alert(`Analysis Complete! Consequence engine processed change ID: ${data.id}`);
                    showTab('dashboard');
                } else {
                    const err = await res.json();
                    alert(`Error: ${err.detail || 'Submission failed'}`);
                }
            } catch (e) {
                alert('Network error while submitting plan: ' + e);
            }
        });
    }

    // ── Simulation Engine ────────────────────────────────────────────────────
    const btnRunSim = document.getElementById('btn-run-simulation');
    if (btnRunSim) {
        btnRunSim.addEventListener('click', async () => {
            const baseType = document.getElementById('sim-base-type');
            const baseCount = document.getElementById('sim-base-count');
            const altType = document.getElementById('sim-alt-type');
            const altCount = document.getElementById('sim-alt-count');
            const multiAz = document.getElementById('sim-multi-az');

            const body = {
                baseline_instance_type: baseType ? baseType.value : 't3.medium',
                baseline_count: baseCount ? parseInt(baseCount.value, 10) : 2,
                alternative_instance_type: altType ? altType.value : 'c6i.xlarge',
                alternative_count: altCount ? parseInt(altCount.value, 10) : 4,
                multi_az: multiAz ? multiAz.checked : true,
                persist: true,
            };

            try {
                const res = await fetch('/api/v1/simulations/compare', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(body),
                });
                if (res.ok) {
                    const data = await res.json();
                    const resultsPanel = document.getElementById('sim-results');
                    const simRec = document.getElementById('sim-rec');
                    const simDelta = document.getElementById('sim-delta');
                    const simAvail = document.getElementById('sim-avail');
                    const simPct = document.getElementById('sim-pct');

                    if (resultsPanel) resultsPanel.classList.remove('hidden');
                    if (simRec) simRec.textContent = data.recommendation;
                    if (simDelta) simDelta.textContent = `+$${data.cost_difference_monthly.toFixed(2)}/mo`;
                    if (simAvail) simAvail.textContent = `+${data.availability_improvement_score.toFixed(0)}% Resilience`;
                    if (simPct) simPct.textContent = `${data.cost_percent_change > 0 ? '+' : ''}${data.cost_percent_change.toFixed(1)}%`;
                }
            } catch (e) {
                console.error('Simulation failed', e);
            }
        });
    }

    // ── Chaos Experiment Triggers ────────────────────────────────────────────
    const chaosButtons = document.querySelectorAll('[data-chaos-type]');
    chaosButtons.forEach(btn => {
        btn.addEventListener('click', async () => {
            const type = btn.getAttribute('data-chaos-type');
            const target = btn.getAttribute('data-chaos-target') || 'mock-sandbox-node-1';

            try {
                const res = await fetch('/api/v1/chaos/experiments', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        name: `Resilience Test: ${type}`,
                        experiment_type: type,
                        target_resource: target,
                        duration_seconds: 30,
                    }),
                });
                const data = await res.json();
                if (res.ok) {
                    alert(`Experiment Complete!\nMTTD: ${data.mttd_seconds}s\nMTTR: ${data.mttr_seconds}s\nAvailability: ${data.availability_percent}%\nObjective Met: ${data.objective_met ? 'YES' : 'NO'}`);

                    const history = document.getElementById('chaos-history');
                    if (history) {
                        while (history.firstChild) history.removeChild(history.firstChild);
                        const card = document.createElement('div');
                        card.className = 'p-3 bg-gray-950 border border-gray-800 rounded flex items-center justify-between';

                        const left = document.createElement('div');
                        const nameSpan = document.createElement('span');
                        nameSpan.className = 'font-bold text-white';
                        nameSpan.textContent = data.name;
                        left.appendChild(nameSpan);

                        const pDesc = document.createElement('p');
                        pDesc.className = 'text-[10px] text-gray-400 mt-0.5';
                        pDesc.textContent = `Target: ${target} • Result: ${(data.result || 'PASSED').toUpperCase()} (SIMULATED_MOCK_MEASUREMENT)`;
                        left.appendChild(pDesc);

                        const right = document.createElement('div');
                        right.className = 'text-right';
                        const availSpan = document.createElement('span');
                        availSpan.className = 'text-emerald-400 font-bold';
                        availSpan.textContent = `${data.availability_percent}% Availability`;
                        right.appendChild(availSpan);

                        const mttdDesc = document.createElement('p');
                        mttdDesc.className = 'text-[10px] text-gray-500';
                        mttdDesc.textContent = `MTTD: ${data.mttd_seconds}s • MTTR: ${data.mttr_seconds}s`;
                        right.appendChild(mttdDesc);

                        card.appendChild(left);
                        card.appendChild(right);
                        history.appendChild(card);
                    }
                } else {
                    alert(`Guardrail Triggered: ${data.detail}`);
                }
            } catch (e) {
                alert('Experiment request error: ' + e);
            }
        });
    });

    // ── Governance Approval ──────────────────────────────────────────────────
    const btnRecordApproval = document.getElementById('btn-record-approval');
    if (btnRecordApproval) {
        btnRecordApproval.addEventListener('click', async () => {
            const passportId = window.currentPassportId;
            if (!passportId) {
                alert('No active passport found to approve.');
                return;
            }
            try {
                const res = await fetch('/api/v1/governance/approvals', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        passport_id: passportId,
                        decision: 'approved',
                        comments: 'Pre-flight signoff via Standalone Console',
                    }),
                });
                if (res.ok) {
                    const data = await res.json();
                    alert(`Approval Recorded! Status: ${data.passport_status}`);
                    const govStatus = document.getElementById('gov-status');
                    if (govStatus) {
                        govStatus.textContent = data.passport_status.toUpperCase();
                        govStatus.className = 'badge-healthy px-2.5 py-1 rounded text-xs font-bold';
                    }
                } else {
                    const err = await res.json();
                    alert(`Approval failed: ${err.detail}`);
                }
            } catch (e) {
                alert('Approval network error: ' + e);
            }
        });
    }

    // Initial data load
    loadPassportDetails();
    refreshDashboardStats();
});

