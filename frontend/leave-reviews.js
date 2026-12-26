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
    const details = add(panel, 'details', '');
    add(details, 'summary', 'Policy evidence and review history');
    for (const ref of review.context_refs) add(details, 'p', 'Evidence · ' + ref);
    for (const event of review.history) {
        add(details, 'p', [event.action_kind, event.recorded_time, event.actor_id,
            event.incident_ref, event.evidence_ref].filter(Boolean).join(' · '));
    }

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
        const button = add(form, 'button', labels[kind]);
        button.className = 'btn-upload';
        form.onsubmit = async (event) => {
            event.preventDefault();
            const initial = ['confirm', 'challenge'].includes(kind);
            const body = { proposal_ref: review.proposal_ref };
            if (initial) {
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
    reviews.forEach(showReview);
    statusLine.textContent = reviews.length ? '' : 'No reviews available.';
}

loadReviews().catch(() => { statusLine.textContent = 'Unable to load reviews. Check access or refresh.'; });
