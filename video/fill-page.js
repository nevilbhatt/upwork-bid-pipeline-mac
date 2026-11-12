// Fills the saved Upwork job page (job.mhtml) with one job. Run by bidvideo.py inside the page.
// Nothing here fetches anything: bidvideo.py blocks every outside request.
(job) => {
    const notes = [];
    const $ = (s, root = document) => root.querySelector(s);
    const $$ = (s, root = document) => [...root.querySelectorAll(s)];
    const hide = (el, why) => { if (el) { el.style.setProperty('display', 'none', 'important'); notes.push('hid: ' + why); } };
    const byText = (re, sel = 'body *') => $$(sel).filter(e => re.test(e.textContent.replace(/\s+/g, ' ').trim()));
    const smallest = (re, sel) => byText(re, sel).sort((a, b) => a.textContent.length - b.textContent.length)[0];

    // Page background: the saved copy shows a blue band low down; the live page is #1a1a1a.
    document.documentElement.style.setProperty('background', '#1a1a1a', 'important');
    document.body.style.setProperty('background', '#1a1a1a', 'important');
    document.body.style.setProperty('padding-bottom', '64px', 'important');
    // The live page sits about 31 px lower under the header than the saved copy.
    const cardTop = document.querySelector('.job-details-card');
    if (cardTop) cardTop.style.setProperty('margin-top', '31px', 'important');

    // Header: the saved copy shows a "Log out" button that isn't visible on the live page.
    const logout = smallest(/^Log out$/, 'a, button, li');
    hide(logout, 'Log out button');

    // Title, posted time, description.
    const title = $('h4 span.flex-1');
    if (title) title.textContent = job.title;
    const posted = $('.posted-on-line span');
    if (posted && job.postedText) posted.textContent = job.postedText;
    const desc = $('[data-test="Description"] p.multiline-text');
    if (desc) desc.textContent = String(job.description || '').replace(/\*\*/g, '').replace(/^#+\s*/gm, '');

    // Feature tiles under the description: keep only the budget, which every job has.
    const mainFeatures = $$('ul.features').find(u => !u.closest('.sidebar'));
    if (mainFeatures) {
      $$(':scope > li', mainFeatures).forEach(li => {
        const t = li.textContent.replace(/\s+/g, ' ').trim();
        const isBudget = /\$\d/.test(t);
        const strongEl = $('strong', li), descEl = $('.description', li) || $('small', li);
        const setTile = (main, sub) => {
          strongEl.textContent = main;
          if (descEl) { if (sub) descEl.textContent = sub; else descEl.style.display = 'none'; }
        };
        if (/hrs\/week/.test(t)) { if (job.workload) setTile(job.workload, job.type === 'FIXED' ? 'Fixed-price' : 'Hourly'); else hide(li, 'tile: hours'); return; }
        if (/months?|weeks?/i.test(t) && !isBudget) { if (job.duration) setTile(job.duration, 'Duration'); else hide(li, 'tile: duration'); return; }
        if (/Expert|Intermediate|Entry/.test(t) && !isBudget) { if (job.tier) setTile(job.tier.label, job.tier.text); else hide(li, 'tile: level'); return; }
        if (!isBudget) { hide(li, 'tile: ' + t.slice(0, 30)); return; }
        const flex = $('.d-flex', li);
        const parts = flex ? $$(':scope > div', flex) : [];
        const dash = flex ? $$(':scope > p', flex) : [];
        const lo = job.budgetMin, hi = job.budgetMax;
        if (parts[0]) $('strong', parts[0]).textContent = lo || hi || '';
        if (job.type === 'FIXED' || !hi || !lo || lo === hi) {
          parts.slice(1).forEach(e => e.remove()); dash.forEach(e => e.remove());
        } else if (parts[1]) $('strong', parts[1]).textContent = hi;
        const sub = $('.description', li);
        if (sub) sub.textContent = job.type === 'FIXED' ? 'Fixed-price' : 'Hourly';
      });
    }
    // Project type ("Ongoing project") isn't in the alert data.
    hide($('ul.segmentations')?.closest('section.air3-card-section'), 'project type');

    // Skills: rebuild from this job's skills.
    const list = $('.skills-list');
    if (list) {
      const first = $(':scope > span', list);
      $$(':scope > span', list).forEach(s => s.remove());
      (job.skills || []).forEach(sk => {
        const c = first.cloneNode(true);
        const t = $('.air3-line-clamp', c) || c;
        t.textContent = sk;
        list.appendChild(c);
      });
      if (!(job.skills || []).length) hide(list.closest('section.air3-card-section'), 'skills (none)');
    }

    // Everything below the skills is specific to the original client or to the saved session.
    hide(byText(/^Activity on this job/, 'h5')[0]?.closest('section.air3-card-section'), 'activity on this job');
    hide($('.extra-jobs-cards'), "client's recent history");
    const foot = $$('div, footer').filter(e => /About Us/.test(e.textContent) && /Release notes/.test(e.textContent) && !e.querySelector('.job-details-card')).sort((a, b) => a.textContent.length - b.textContent.length)[0];
    hide(foot, 'footer');
    // Keep only the header and the job card: hide every other branch of the page
    // (footer, banners, recent history, widgets).
    const card = $('.job-details-card');
    const nav = smallest(/Find work.*Messages/, 'header, nav, div');
    if (card) {
      let a = card;
      while (a && a !== document.body) {
        const parent = a.parentElement;
        if (!parent) break;
        [...parent.children].forEach(sib => {
          if (sib === a || ['SCRIPT', 'STYLE', 'LINK', 'META'].includes(sib.tagName)) return;
          if (nav && (sib === nav || sib.contains(nav))) return;
          if (getComputedStyle(sib).display === 'none') return;
          hide(sib, 'other branch: ' + (sib.className || sib.tagName).toString().slice(0, 40));
        });
        a = parent;
      }
    }

    // Sidebar: hide Connects (the saved account's own balance) and anything the alert doesn't give.
    const side = $('.sidebar');
    if (side) {
      hide(smallest(/Available Connects/, '.sidebar div, .sidebar section'), 'available connects');
      hide(smallest(/Send a proposal for/, '.sidebar div, .sidebar section'), 'send a proposal for');
      const about = $('[data-test="about-client-container"]', side);
      if (about) {
        const ver = smallest(/Payment method verified/, '[data-test="about-client-container"] div');
        if (job.verified !== 'Yes') hide(ver, 'payment verified (not verified)');
        const rating = $('.rating', about);
        if (job.rating && Number(job.rating) > 0) {
          const v = $('.air3-rating-value-text', about); if (v) v.textContent = Number(job.rating).toFixed(1);
          const fill = $$('[style*="width"]', rating).find(e => /%/.test(e.style.width));
          if (fill) fill.style.width = (Number(job.rating) / 5 * 100) + '%';
          hide($('span.nowrap', rating), 'review count');
        } else hide(rating, 'rating (none)');
        $$('ul.features > li', about).forEach(li => {
          const strong = $('strong', li);
          const t = li.textContent.replace(/\s+/g, ' ').trim();
          if (strong && strong.textContent.trim() === 'France' || /^France/.test(t)) {
            if (job.country) {
              strong.textContent = job.country;
              const rest = $$(':scope > *:not(strong)', li);
              // The live page shows "City 11:49 AM" here; show the city only, never a made-up time.
              if (job.city && rest[0]) { rest[0].textContent = job.city; rest.slice(1).forEach(e => hide(e, 'client local time')); }
              else rest.forEach(e => hide(e, 'client local time'));
            }
            else hide(li, 'country (none)');
          } else hide(li, 'client: ' + t.slice(0, 30));
        });
      }
      const linkInput = $('input', side);
      if (linkInput) { linkInput.value = job.url; linkInput.setAttribute('value', job.url); }
    }
    return notes;
}
