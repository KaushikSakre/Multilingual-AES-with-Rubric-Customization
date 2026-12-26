// Shows a spinner while a form is being sent and blocks double submits.
document.querySelectorAll('form[method="POST" i]').forEach(form => {
    form.addEventListener('submit', event => {
        if (form.dataset.sending) return event.preventDefault();
        form.dataset.sending = 'yes';
        // A class, not "disabled": a disabled button would drop its name/value from the request.
        event.submitter?.classList.add('is-loading');
        if (form.dataset.busyText) {
            const note = document.createElement('p');
            note.className = 'busy-note';
            note.setAttribute('role', 'status');
            note.textContent = form.dataset.busyText;
            form.append(note);
        }
    });
});

// Reset when the page is restored with the browser's Back button.
window.addEventListener('pageshow', () => {
    document.querySelectorAll('form[data-sending]').forEach(form => delete form.dataset.sending);
    document.querySelectorAll('.is-loading').forEach(el => el.classList.remove('is-loading'));
    document.querySelectorAll('.busy-note').forEach(el => el.remove());
});
