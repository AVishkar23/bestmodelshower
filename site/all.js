// Says when the page last refreshed, in the reader's own time.
for (const t of document.querySelectorAll('time[data-checked]')) {
  const d = new Date(t.dateTime), h = (Date.now() - d) / 36e5, day = x => x.toDateString();
  const y = new Date(); y.setDate(y.getDate() - 1);
  t.textContent = h > 48 ? `not refreshed for ${Math.floor(h / 24)} days` :
    (day(d) === day(new Date()) ? 'today' : day(d) === day(y) ? 'yesterday' : d.toLocaleDateString('en-US', {month: 'short', day: 'numeric'})) +
    ' at ' + d.toLocaleTimeString('en-US', {hour: 'numeric', minute: '2-digit'});
}
// Brings the current category into view in the scrolling row on phones.
const here = document.querySelector('.pick [aria-current]');
if (here) here.closest('ul').scrollLeft = here.offsetLeft - innerWidth / 3;
