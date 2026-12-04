// Runs in <head>, before the page is painted, so a stored dark theme doesn't flash light.
if (localStorage.getItem('theme') === 'dark') {
    document.documentElement.classList.add('dark');
}
