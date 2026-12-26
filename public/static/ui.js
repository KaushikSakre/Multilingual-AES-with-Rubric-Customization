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

// Light and dark theme. The starting theme is set in the page head to avoid a flash.
const toggle = document.getElementById('theme-toggle');
function labelToggle() {
    const label = document.documentElement.dataset.theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode';
    toggle.setAttribute('aria-label', label);
    toggle.title = label;
}
if (toggle) {
    labelToggle();
    toggle.addEventListener('click', () => {
        const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
        document.documentElement.dataset.theme = next;
        try { localStorage.setItem('theme', next); } catch (err) { /* private mode */ }
        labelToggle();
    });
}

// Fade sections in as they are scrolled into view. Without this script they are simply visible.
if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver(entries => entries.forEach(entry => {
        if (entry.isIntersecting) {
            entry.target.classList.add('visible');
            observer.unobserve(entry.target);
        }
    }), { threshold: 0.1 });
    document.querySelectorAll('[data-reveal]').forEach(el => {
        el.classList.add('reveal');
        observer.observe(el);
    });
}
