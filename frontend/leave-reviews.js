const endpoint = '/api/v1/leave-amendments';
const statusLine = document.querySelector('#status');

async function request(path, options) {
    const response = await fetch(endpoint + path, { ...options, redirect: 'error', cache: 'no-store' });
    if (response.status === 401) document.querySelector('#signin').hidden = false;
    return response;
}

const labels = {
    confirm: 'Confirm assessment', challenge: 'Challenge and escalate',
    approved: 'Approve revision', rejected: 'Reject revision', published: 'Publish revision',
    proposed: 'Propose incident link', confirmed: 'Confirm link', declined: 'Reject link',
    disputed: 'Request correction', retained: 'Keep link', revoked: 'Revoke link',
};

function add(parent, tag, value) {
    const element = document.createElement(tag);
    element.textContent = value;
    parent.append(element);
    return element;
}

function showRisk(panel, review) {
    const risk = review.risk;
    if (!risk) return;
    const section = add(panel, 'section', '');
    section.className = 'risk';
    section.dataset.risk = risk.state;
    const label = {
        active: 'Active warning · Reassess impact',
        advisory: 'Advisory · Evidence may be out of date',
        unavailable: 'Historical check unavailable · Follow existing review rules',
        'no-match': 'No matching historical risk',
    };
    add(section, 'h3', (review.sequence ? 'At assessment · ' : '') + label[risk.state]);
    const delays = [risk.graph_lag, risk.vector_lag].filter(value => value != null);
    const age = value => value == null ? 'unknown' : Math.ceil(value) + 's';
    add(section, 'small', delays.length ?
        'Graph lag ' + age(risk.graph_lag) + ' · Vector lag ' + age(risk.vector_lag) +
        ' · Limit ' + risk.threshold + 's' : 'Freshness unknown');
    if (risk.redacted) add(section, 'p', 'Some supporting evidence is no longer available.');
    for (const item of risk.cases) {
        const outcomes = item.outcomes.map(o => ({
            disputed: 'Disputed incident (still active)', confirmed: 'Confirmed incident', risk: 'Documented risk',
        })[o.state]);
        const details = add(section, 'details', '');
        add(details, 'summary', [item.reason, 'Policy ' + item.policy_version, item.resolution, ...outcomes].join(' · '));
        const history = add(details, 'div', '');
        details.ontoggle = async () => {
            history.replaceChildren();
            if (!details.open) return;
            history.textContent = 'Checking access…';
            try {
                const response = await request('/precedents/' + encodeURIComponent(item.decision));
                if (!response.ok) throw new Error();
                const { history: events, documents } = await response.json();
                history.replaceChildren();
                if (!details.open) return;
                for (const doc of documents) {
                    const link = add(add(history, 'p', ''), 'a', 'Download · ' + doc.name);
                    link.href = endpoint + '/precedents/' + encodeURIComponent(item.decision) +
                        '/documents/' + encodeURIComponent(doc.id);
                }
                for (const event of events) {
                    add(history, 'p', [event.recorded_time, event.action_kind, event.outcome_class,
                        event.sequence > item.sequence ? 'Later event' : ''].filter(Boolean).join(' · '));
                    for (const ref of [...(event.context_refs || []), event.evidence_ref, event.outcome_ref].filter(Boolean)) {
                        add(history, 'small', 'Supporting reference · ' + ref);
                    }
                }
            } catch {
                history.textContent = 'Supporting evidence unavailable.';
            }
        };
    }
    if (review.reassessment_reason) add(section, 'p', 'Maintainer rationale · ' + review.reassessment_reason);
}

const report = document.querySelector('#overrides');
report.ontoggle = async () => {
    const output = report.querySelector('p');
    output.textContent = '';
    if (!report.open) return;
    output.textContent = 'Loading report…';
    try {
        const response = await request('/override-report');
        if (!response.ok) throw new Error();
        const data = await response.json();
        output.textContent = data.decisions ?
            data.overrides + ' of ' + data.decisions + ' decisions had an override (' +
            (100 * data.override_rate).toFixed(1) + '%) as of ' + data.as_of : 'No recorded decisions.';
    } catch {
        output.textContent = 'Override report unavailable.';
    }
};

function addReplay(details, review) {
    const select = add(add(details, 'label', 'Review as recorded at '), 'select', '');
    add(select, 'option', 'Choose an event').value = '';
    for (const event of review.history) {
        add(select, 'option', event.action_kind + ' · ' + event.recorded_time).value = event.recorded_time;
    }
    const output = add(details, 'div', '');
    output.setAttribute('aria-live', 'polite');
    select.onchange = async () => {
        output.replaceChildren();
        if (!select.value) return;
        select.disabled = true;
        try {
            const response = await request('/' + review.revision_id + '/audit?as_of=' + encodeURIComponent(select.value));
            if (!response.ok) throw new Error();
            const {assessment, status, later_events} = await response.json();
            add(output, 'h3', 'Original assessment · ' + assessment.impact);
            for (const ref of assessment.context_refs) add(output, 'p', 'Evidence · ' + ref);
            const risk = assessment.risk;
            if (risk) {
                const lag = value => value == null ? 'unknown' : value + 's';
                add(output, 'p', 'Recorded warning · ' + risk.state + ' · ' + risk.freshness +
                    ' · Graph ' + lag(risk.graph_lag) + ' · Vector ' + lag(risk.vector_lag) +
                    ' · Limit ' + risk.threshold + 's');
            }
            if (assessment.reassessment_reason) add(output, 'p', assessment.reassessment_reason);
            add(output, 'h3', 'Through selected event · ' + status);
            for (const event of later_events) {
                add(output, 'p', [event.action_kind, event.outcome_class, event.recorded_time,
                    event.incident_ref, event.evidence_ref].filter(Boolean).join(' · '));
            }
        } catch {
            output.textContent = 'Review history unavailable.';
        } finally {
            select.disabled = false;
        }
    };
}

function showReview(review) {
    const card = document.querySelector('#review').content.firstElementChild.cloneNode(true);
    card.querySelector('small').textContent = 'Policy ' + review.policy_version + ' · Revision ' + review.revision_id;
    card.querySelector('h2').textContent = review.amendment_summary;
    card.querySelector('p').textContent = review.impact_assessment;
    const panel = card.querySelector('.actions');
    const result = card.querySelector('[role=status]');
    const scope = review.within_limits ? 'Within limits' : 'Outside delegated limits';
    add(panel, 'strong', [review.impact, scope, review.status, review.is_current ? '' : 'Superseded'].filter(Boolean).join(' · '));
    if (review.status === 'pending' && (!review.within_limits || review.impact !== 'nonfinancial')) {
        add(panel, 'p', 'Creator review required after confirmation.');
    }
    showRisk(panel, review);
    const details = add(panel, 'details', '');
    add(details, 'summary', 'Policy evidence and review history');
    for (const ref of review.context_refs) add(details, 'p', 'Evidence · ' + ref);
    for (const event of review.history) {
        add(details, 'p', [event.action_kind, event.recorded_time, event.actor_id,
            event.incident_ref, event.evidence_ref].filter(Boolean).join(' · '));
    }

    if (review.history.length) addReplay(details, review);

    function control(kind, incident) {
        const form = add(panel, 'form', '');
        const field = label => {
            const input = add(add(form, 'label', label), 'input', '');
            input.required = true;
            input.pattern = '[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}';
            return input;
        };
        const incidentId = kind === 'proposed' && field('Incident UUID');
        const evidence = (incident || incidentId || kind === 'challenge') && field(labels[kind] + ' · Evidence UUID');
        let reason;
        if (kind === 'confirm' && review.risk?.state === 'active') {
            reason = add(add(form, 'label', 'Explain why the original assessment still holds'), 'textarea', '');
            reason.required = true;
            reason.maxLength = 2000;
        }
        const button = add(form, 'button', labels[kind]);
        button.className = 'btn-upload';
        form.onsubmit = async (event) => {
            event.preventDefault();
            const initial = ['confirm', 'challenge'].includes(kind);
            const body = { proposal_ref: review.proposal_ref };
            if (initial) {
                if (review.risk) body.review_id = review.risk.review_id;
                if (reason) {
                    body.reason = reason.value.trim();
                    if (!body.reason) {
                        result.textContent = 'Enter a reason before confirming.';
                        reason.focus();
                        return;
                    }
                }
                if (evidence) body.evidence_ref = evidence.value;
            } else {
                body.sequence = review.sequence;
                body.action = { kind };
                if (evidence) {
                    body.action.incident_ref = incident || incidentId.value;
                    body.action.evidence_ref = evidence.value;
                }
            }
            for (const b of panel.querySelectorAll('button')) b.disabled = true;
            result.textContent = 'Saving…';
            try {
                const response = await request('/' + review.revision_id + (initial ? '/confirm' : '/actions'), {
                    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
                });
                if ([401, 403, 404, 409].includes(response.status)) {
                    result.textContent = 'This review is no longer available for that action. Refresh your reviews.';
                    return;
                }
                if (!response.ok) throw new Error();
                await loadReviews();
            } catch {
                result.textContent = 'Could not verify the action. Refresh or retry.';
                for (const b of panel.querySelectorAll('button')) b.disabled = false;
            }
        };
    }
    for (const kind of review.actions) control(kind);
    for (const link of review.incidents) {
        add(panel, 'p', 'Incident ' + link.incident_ref + ' · ' + link.state + (link.active ? ' · Active' : ' · Inactive'));
        for (const kind of link.actions) control(kind, link.incident_ref);
    }
    document.querySelector('#reviews').append(card);
}

async function loadReviews() {
    const response = await request('/lifecycle');
    if (!response.ok) throw new Error();
    const reviews = await response.json();
    document.querySelector('#reviews').replaceChildren();
    report.open = false;
    reviews.forEach(showReview);
    statusLine.textContent = reviews.length ? '' : 'No reviews available.';
}

loadReviews().catch(() => { statusLine.textContent = 'Unable to load reviews. Check access or refresh.'; });
