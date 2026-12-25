const endpoint = '/api/v1/leave-amendments';
const statusLine = document.querySelector('#status');

async function request(path, options) {
    const response = await fetch(endpoint + path, { ...options, redirect: 'error', cache: 'no-store' });
    if (response.status === 401) document.querySelector('#signin').hidden = false;
    return response;
}

function showReview(review) {
    const card = document.querySelector('#review').content.firstElementChild.cloneNode(true);
    card.querySelector('small').textContent = `Policy ${review.policy_version} · Revision ${review.revision_id}`;
    card.querySelector('h2').textContent = review.amendment_summary;
    card.querySelector('p').textContent = review.impact_assessment;
    const button = card.querySelector('button');
    const result = card.querySelector('[role=status]');
    button.addEventListener('click', async () => {
        button.disabled = true;
        result.textContent = 'Recording confirmation…';
        result.dataset.state = 'pending';
        try {
            const response = await request(`/${encodeURIComponent(review.revision_id)}/confirm`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ proposal_ref: review.proposal_ref }),
            });
            if ([401, 403, 404, 409].includes(response.status)) {
                result.dataset.state = 'error';
                result.textContent = 'This review is no longer available to confirm. Refresh your reviews.';
                return;
            }
            if (!response.ok || !(await response.json()).event_id) throw new Error();
            button.hidden = true;
            result.dataset.state = 'success';
            result.textContent = 'Assessment confirmed. The amendment remains unpublished.';
        } catch {
            result.dataset.state = 'error';
            result.textContent = 'Confirmation could not be verified. You can safely retry.';
            button.disabled = false;
        }
    });
    document.querySelector('#reviews').append(card);
}

try {
    const response = await request('');
    if (response.status === 401 || response.status === 403) {
        statusLine.textContent = 'Sign in with a Maintainer account to see assigned reviews.';
    } else {
        if (!response.ok) throw new Error();
        const reviews = await response.json();
        reviews.forEach(showReview);
        statusLine.textContent = reviews.length ? '' : 'You have no pending leave reviews.';
    }
} catch {
    statusLine.textContent = 'Reviews could not be loaded. Refresh to try again.';
}
