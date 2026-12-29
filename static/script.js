(function () {
  'use strict';

  let pageInitialized = false;

  document.addEventListener('DOMContentLoaded', () => {
    const retryBtn = document.getElementById('site-retry-btn');
    if (retryBtn) {
      retryBtn.addEventListener('click', loadSiteData);
    }
    loadSiteData();
  });

  async function loadSiteData() {
    const errorBanner = document.getElementById('site-load-error');
    if (errorBanner) errorBanner.hidden = true;

    try {
      const response = await fetch('data.json');
      if (!response.ok) throw new Error(`Unable to load data.json (${response.status})`);

      const data = await response.json();
      populatePage(data);
      if (!pageInitialized) {
        pageInitialized = true;
        initializePage();
      }
    } catch (error) {
      console.error('JAGAVE content failed to load:', error);
      if (errorBanner) errorBanner.hidden = false;
      // Ensure core form and navigation still work even if content load fails.
      if (!pageInitialized) {
        pageInitialized = true;
        initializeCoreInteractivity();
        revealAllWithoutAnimation();
      }
    }
  }

  function setText(selector, value) {
    const element = document.querySelector(selector);
    if (element) element.textContent = value || '';
  }

  function setHtml(selector, html) {
    const element = document.querySelector(selector);
    if (element) element.innerHTML = html || '';
  }

  function escapeHtml(value) {
    return String(value || '').replace(/[&<>"']/g, (character) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#039;',
    }[character]));
  }

  /**
   * Escape all HTML first, then restore only safe inline editorial emphasis
   * (<em>...</em> and <br>) so untrusted markup can never execute.
   */
  function renderFormattedText(value) {
    return escapeHtml(value)
      .replace(/&lt;em&gt;/gi, '<em>')
      .replace(/&lt;\/em&gt;/gi, '</em>')
      .replace(/&lt;br\s*\/?&gt;/gi, '<br>');
  }

  function setFormattedMarkup(selector, value) {
    const element = document.querySelector(selector);
    if (element) element.innerHTML = renderFormattedText(value || '');
  }

  function bindImageFallback(image) {
    if (!image) return;
    image.addEventListener(
      'error',
      () => {
        image.style.display = 'none';
        const frame = image.closest('.hero-frame, .card-img, .product-img');
        if (frame) frame.classList.add('is-empty');
      },
      { once: true }
    );
  }

  function setImage(selector, imageUrl, alt) {
    const image = document.querySelector(selector);
    if (!image) return;
    bindImageFallback(image);
    image.src = imageUrl;
    image.alt = alt || '';
  }

  function createLink(link, className) {
    return `<a href="${escapeHtml(link.href)}"${className ? ` class="${className}"` : ''} data-hover>${escapeHtml(link.label)}</a>`;
  }

  function populatePage(data) {
    if (!data || !data.site) return;

    document.title = data.site.title;
    setText('#nav-brand', data.site.brand);
    setText('#nav-mark', data.site.mark);
    setText('#footer-brand', data.site.brand);
    setText('#footer-mark', data.site.mark);

    setHtml(
      '#nav-links',
      data.site.nav.map((link) => `<li>${createLink(link)}</li>`).join('')
    );
    setHtml(
      '#mobile-menu',
      data.site.nav
        .map(
          (link, index) =>
            `<a href="${escapeHtml(link.href)}"><span class="num">${String(index + 1).padStart(2, '0')}</span>${escapeHtml(link.label)}</a>`
        )
        .join('')
    );
    setText('#nav-waitlist', data.site.waitlistLabel);

    populateHero(data.hero);
    populateMarquee(data.marquee);
    populateManifesto(data.manifesto);
    populatePrinciples(data.principles);
    populateFormula(data.formula);
    populateIngredients(data.ingredients);
    populateRitual(data.ritualMeta, data.ritual);
    populatePreview(data.preview);
    populateTestimonial(data.testimonial);
    populateWaitlist(data.waitlist);
    populateFooter(data.footer);
  }

  function populateHero(hero) {
    if (!hero) return;
    setText('#hero-eyebrow-left', hero.eyebrow[0]);
    setText('#hero-eyebrow-right', hero.eyebrow[1]);
    setText('#hero-title-leading', hero.title.leading);
    setText('#hero-title-emphasis', hero.title.emphasis);
    setText('#hero-title-trailing', hero.title.trailing);
    setText('#hero-sub', hero.subheadline);
    setText('#hero-frame-tag', hero.frameTag);
    setText('#hero-frame-num', hero.frameNote);
    setText('#hero-side-text', hero.sideText);
    setImage('#hero-image', hero.imageUrl, hero.imageAlt);

    setHtml(
      '#hero-cta',
      hero.ctas
        .map(
          (cta, index) =>
            `<a href="${escapeHtml(cta.href)}" class="btn${index ? ' btn-ghost' : ''}" data-hover>` +
            `<span${index ? ' class="underline"' : ''}>${escapeHtml(cta.label)}</span>` +
            (index ? '' : '<span class="arrow" aria-hidden="true">→</span>') +
            '</a>'
        )
        .join('')
    );

    setHtml(
      '#hero-meta',
      hero.meta
        .map(
          (item) =>
            `<div class="hero-meta-item"><span class="label">${escapeHtml(item.label)}</span><span class="value">${escapeHtml(item.value)}</span></div>`
        )
        .join('')
    );
  }

  function populateMarquee(items) {
    if (!Array.isArray(items)) return;
    const renderItems = () =>
      items.map((item) => `<span class="marquee-item">${escapeHtml(item)}</span>`).join('');

    // Keep repeated copies in equal-width groups so the animation loops seamlessly
    // without a gap seam jump on desktop or mobile.
    setHtml(
      '[data-list="marquee"]',
      `<div class="marquee-group">${renderItems()}</div>` +
        `<div class="marquee-group" aria-hidden="true">${renderItems()}</div>`
    );
  }

  function populateManifesto(manifesto) {
    if (!manifesto) return;
    setText('#manifesto-section-num', manifesto.sectionNum);
    setText('#manifesto-label', manifesto.label);
    setFormattedMarkup('#manifesto-title', manifesto.title);
    setText('#manifesto-text', manifesto.text);
    setText('#manifesto-signature', manifesto.signature);
    setText('#manifesto-founder', manifesto.founder);
  }

  function populatePrinciples(principles) {
    if (!principles) return;
    setText('#principles-section-num', principles.sectionNum);
    setFormattedMarkup('#principles-title', principles.title);
    setText('#principles-description', principles.description);

    setHtml(
      '[data-list="principles"]',
      principles.items
        .map(
          (item) =>
            `<div class="feature-col">` +
            `<span class="feature-num">${escapeHtml(item.number)}</span>` +
            `<h3 class="feature-title">${renderFormattedText(item.title)}</h3>` +
            `<p class="feature-body">${escapeHtml(item.body)}</p>` +
            `<div class="feature-spec">${item.specs
              .map(
                (spec) =>
                  `<div class="feature-spec-row"><span class="k">${escapeHtml(spec.label)}</span><span class="v">${escapeHtml(spec.value)}</span></div>`
              )
              .join('')}</div></div>`
        )
        .join('')
    );
  }

  function populateFormula(formula) {
    if (!formula) return;
    setText('#formula-section-num', formula.sectionNum);
    setFormattedMarkup('#formula-title', formula.title);
    setText('#formula-description', formula.description);
    setText('#formula-meta', formula.meta);
    setText('#pin-progress-label', formula.progressLabel);
    setText('#pin-instructions', formula.instructions);
  }

  function populateIngredients(ingredients) {
    if (!Array.isArray(ingredients)) return;
    setHtml(
      '[data-list="ingredients"]',
      ingredients
        .map(
          (ingredient, index) =>
            `<article class="formula-card" data-hover>` +
            `<span class="card-num">${String(index + 1).padStart(2, '0')}</span>` +
            `<div class="card-img"><img src="${escapeHtml(ingredient.imageUrl)}" alt="${escapeHtml(ingredient.imageAlt)}" loading="lazy" decoding="async"></div>` +
            `<span class="card-label">— ${escapeHtml(ingredient.cosmeticBenefit)}</span>` +
            `<h3 class="card-title">${escapeHtml(ingredient.name)}</h3>` +
            `<p class="card-latin">${escapeHtml(ingredient.botanicalName)}</p>` +
            `<p class="card-body">${escapeHtml(ingredient.description)}</p>` +
            `<div class="card-foot"><span class="origin">${escapeHtml(ingredient.origin)} ↗</span><span class="dose">${escapeHtml(ingredient.dose)}</span></div>` +
            `</article>`
        )
        .join('')
    );
    document.querySelectorAll('[data-list="ingredients"] img').forEach(bindImageFallback);
  }

  function populateRitual(ritualMeta, ritual) {
    if (!ritualMeta || !Array.isArray(ritual)) return;
    setText('#ritual-section-num', ritualMeta.sectionNum);
    setFormattedMarkup('#ritual-title', ritualMeta.title);
    setText('#ritual-description', ritualMeta.description);

    setHtml(
      '[data-list="ritual"]',
      ritual
        .map(
          (step, index) =>
            `<div class="ritual-step">` +
            `<span class="step-num">— Step ${String(index + 1).padStart(2, '0')}</span>` +
            `<h3 class="step-title">${renderFormattedText(step.title)}</h3>` +
            `<div class="step-body">${escapeHtml(step.description)}<div class="detail">↗ ${escapeHtml(step.detail)}</div></div>` +
            `</div>`
        )
        .join('')
    );
  }

  function populatePreview(preview) {
    if (!preview) return;
    setText('#preview-section-num', preview.sectionNum);
    setFormattedMarkup('#preview-title', preview.title);
    setText('#preview-description', preview.description);

    setHtml(
      '[data-list="preview"]',
      preview.cards
        .map((card) => {
          const href = escapeHtml(card.ctaHref || '#formula');
          return (
            `<article class="product-card" data-hover>` +
            `<div class="product-img"><span class="product-tag">${escapeHtml(card.tag)}</span><img src="${escapeHtml(card.imageUrl)}" alt="${escapeHtml(card.imageAlt)}" loading="lazy" decoding="async"></div>` +
            `<div class="product-meta"><span class="label">${escapeHtml(card.label)}</span></div>` +
            `<h3 class="product-name">${renderFormattedText(card.name)}</h3>` +
            `<p class="product-desc">${escapeHtml(card.description)}</p>` +
            `<div class="product-foot"><a class="btn" href="${href}" data-hover>${escapeHtml(card.cta)} <span class="arrow" aria-hidden="true">→</span></a></div>` +
            `</article>`
          );
        })
        .join('')
    );
    document.querySelectorAll('[data-list="preview"] img').forEach(bindImageFallback);
  }

  function populateTestimonial(testimonial) {
    if (!testimonial) return;
    setFormattedMarkup('#testimonial-quote', testimonial.quote);
    setText('#testimonial-name', testimonial.name);
    setText('#testimonial-role', testimonial.role);
  }

  function populateWaitlist(waitlist) {
    if (!waitlist) return;
    setText('#waitlist-section-num', waitlist.sectionNum);
    setFormattedMarkup('#waitlist-title', waitlist.title);
    setText('#waitlist-description', waitlist.description);
    const emailInput = document.querySelector('#waitlist-email');
    if (emailInput) emailInput.placeholder = waitlist.placeholder || '';
    setText('#waitlist-button', waitlist.button);
    setText('#waitlist-note', waitlist.note);
    setText('#waitlist-success', waitlist.success);
  }

  function populateFooter(footer) {
    if (!footer) return;
    setText('#footer-description', footer.description);
    setText('#footer-explore-title', footer.exploreTitle);
    setText('#footer-studio-title', footer.studioTitle);
    setText('#footer-connect-title', footer.connectTitle);
    setHtml('#footer-explore-links', footer.explore.map((link) => `<li>${createLink(link)}</li>`).join(''));
    setHtml('#footer-studio-links', footer.studio.map((link) => `<li>${createLink(link)}</li>`).join(''));
    setHtml('#footer-connect-links', footer.connect.map((link) => `<li>${createLink(link)}</li>`).join(''));
    setText('#footer-copyright', footer.copyright);
    setText('#footer-credit', footer.credit);
  }

  /**
   * Core interactivity (waitlist form, navigation, mobile menu, back-to-top)
   * runs first and independently of GSAP/Lenis so a CDN outage never breaks the site.
   */
  function initializeCoreInteractivity(getLenis) {
    initializeWaitlistForm();

    const mobileMenu = document.getElementById('mobile-menu');
    const navBurger = document.getElementById('nav-burger');

    function setMobileMenuOpen(isOpen, restoreFocus) {
      if (!mobileMenu || !navBurger) return;
      navBurger.classList.toggle('is-open', isOpen);
      navBurger.setAttribute('aria-expanded', String(isOpen));
      navBurger.setAttribute('aria-label', isOpen ? 'Close navigation menu' : 'Open navigation menu');
      mobileMenu.classList.toggle('is-open', isOpen);
      mobileMenu.inert = !isOpen;
      document.body.style.overflow = isOpen ? 'hidden' : '';

      if (isOpen) {
        const firstLink = mobileMenu.querySelector('a, button');
        if (firstLink) firstLink.focus();
      } else if (restoreFocus) {
        navBurger.focus();
      }
    }

    if (navBurger && mobileMenu) {
      mobileMenu.inert = true;
      navBurger.addEventListener('click', () => {
        const nextOpen = !mobileMenu.classList.contains('is-open');
        setMobileMenuOpen(nextOpen, !nextOpen);
      });

      document.addEventListener('keydown', (event) => {
        if (!mobileMenu.classList.contains('is-open')) return;
        if (event.key === 'Escape') {
          event.preventDefault();
          setMobileMenuOpen(false, true);
          return;
        }
        // Focus trap inside open mobile menu dialog
        if (event.key === 'Tab') {
          const focusables = [navBurger, ...mobileMenu.querySelectorAll('a[href], button')];
          if (focusables.length < 2) return;
          const first = focusables[0];
          const last = focusables[focusables.length - 1];
          if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last.focus();
          } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first.focus();
          }
        }
      });
    }

    document.querySelectorAll('a[href^="#"]').forEach((link) => {
      link.addEventListener('click', (event) => {
        const href = link.getAttribute('href');
        if (!href || href.length < 2) return;
        const target = document.querySelector(href);
        if (!target) return;
        event.preventDefault();
        const lenis = typeof getLenis === 'function' ? getLenis() : null;
        if (lenis) lenis.scrollTo(target, { offset: -60, duration: 1.4 });
        else target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        setMobileMenuOpen(false, false);
      });
    });

    const nav = document.getElementById('nav');
    const backToTop = document.getElementById('back-to-top');
    function updateNav() {
      const y = window.scrollY;
      if (nav) nav.classList.toggle('is-scrolled', y > 50);
      if (backToTop) backToTop.classList.toggle('is-shown', y > 600);
    }
    window.addEventListener('scroll', updateNav, { passive: true });
    updateNav();

    if (backToTop) {
      backToTop.addEventListener('click', () => {
        const lenis = typeof getLenis === 'function' ? getLenis() : null;
        if (lenis) lenis.scrollTo(0, { duration: 1.4 });
        else window.scrollTo({ top: 0, behavior: 'smooth' });
      });
    }
  }

  function revealAllWithoutAnimation() {
    document
      .querySelectorAll('#hero-eyebrow, #hero-title, #hero-sub, #hero-cta, #hero-meta, #hero-right')
      .forEach((element) => {
        element.style.opacity = '1';
        element.style.transform = 'none';
      });
    const sig = document.getElementById('manifesto-sig');
    if (sig) sig.style.opacity = '1';
    document.querySelectorAll('.ritual-step, .product-card').forEach((el) => el.classList.add('is-in'));
    const pinStage = document.getElementById('pin-stage');
    const pinBar = document.getElementById('pin-bar');
    if (pinStage) {
      pinStage.classList.add('is-scrollable');
    }
    if (pinBar) pinBar.style.width = '100%';
  }

  function initializePage() {
    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const isCoarsePointer = window.matchMedia('(pointer: coarse)').matches;
    let lenis = null;

    // 1. Register critical interactive features first (zero CDN dependency).
    initializeCoreInteractivity(() => lenis);

    // 2. Custom cursor only for fine-pointer devices without reduced motion.
    if (!isCoarsePointer && !prefersReducedMotion) {
      initializeCursor();
    }

    // 3. Guard GSAP/ScrollTrigger/Lenis independently so failures degrade gracefully.
    const hasGsap = typeof window.gsap !== 'undefined' && typeof window.ScrollTrigger !== 'undefined';
    if (!hasGsap) {
      revealAllWithoutAnimation();
      return;
    }

    try {
      window.gsap.registerPlugin(window.ScrollTrigger);

      if (!prefersReducedMotion && typeof window.Lenis !== 'undefined') {
        lenis = new window.Lenis({
          duration: 1.2,
          easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
          smoothWheel: true,
          smoothTouch: false,
        });
        lenis.on('scroll', window.ScrollTrigger.update);
        window.gsap.ticker.add((time) => {
          lenis.raf(time * 1000);
        });
        window.gsap.ticker.lagSmoothing(0);
      }

      initializeHeroAnimation(prefersReducedMotion);
      initializeManifestoAnimation(prefersReducedMotion);
      initializeRitualReveal(prefersReducedMotion);
      initializePreviewReveal(prefersReducedMotion);
      initializeHorizontalFormula(prefersReducedMotion);
      initializeSectionAnimations(prefersReducedMotion);
    } catch (error) {
      console.error('Animation setup failed; falling back to static layout:', error);
      revealAllWithoutAnimation();
    }
  }

  function initializeCursor() {
    const dot = document.querySelector('.cursor-dot');
    const ring = document.querySelector('.cursor-ring');
    if (!dot || !ring) return;

    document.body.classList.add('has-custom-cursor');

    let mouseX = -100;
    let mouseY = -100;
    let ringX = mouseX;
    let ringY = mouseY;
    let isVisible = false;
    let activeHoverTarget = null;
    let rafId = null;

    function setVisible(visible) {
      isVisible = visible;
      dot.classList.toggle('is-visible', visible);
      ring.classList.toggle('is-visible', visible);
      dot.classList.toggle('is-hidden', !visible);
      ring.classList.toggle('is-hidden', !visible);
    }

    function setHoverTarget(target) {
      if (target === activeHoverTarget) return;
      activeHoverTarget = target;
      dot.classList.toggle('is-hover', Boolean(target));
      ring.classList.toggle('is-hover', Boolean(target));
    }

    function updateContrast(event) {
      const target = event.target instanceof Element ? event.target : null;
      const isInverted = Boolean(target && target.closest('.newsletter, footer, .mobile-menu.is-open'));
      dot.classList.toggle('is-inverted', isInverted);
      ring.classList.toggle('is-inverted', isInverted);
    }

    function tick() {
      const dx = mouseX - ringX;
      const dy = mouseY - ringY;
      ringX += dx * 0.18;
      ringY += dy * 0.18;
      ring.style.transform = `translate3d(${ringX}px, ${ringY}px, 0) translate(-50%, -50%)`;

      if (Math.abs(dx) > 0.25 || Math.abs(dy) > 0.25) {
        rafId = requestAnimationFrame(tick);
      } else {
        ringX = mouseX;
        ringY = mouseY;
        ring.style.transform = `translate3d(${ringX}px, ${ringY}px, 0) translate(-50%, -50%)`;
        rafId = null;
      }
    }

    document.addEventListener(
      'pointermove',
      (event) => {
        if (event.pointerType && event.pointerType !== 'mouse') return;
        mouseX = event.clientX;
        mouseY = event.clientY;
        dot.style.transform = `translate3d(${mouseX}px, ${mouseY}px, 0) translate(-50%, -50%)`;
        if (!isVisible) setVisible(true);
        updateContrast(event);
        if (rafId === null) {
          rafId = requestAnimationFrame(tick);
        }
      },
      { passive: true }
    );

    document.addEventListener(
      'pointerover',
      (event) => {
        if (event.pointerType && event.pointerType !== 'mouse') return;
        const target =
          event.target instanceof Element
            ? event.target.closest('[data-hover], a, button, input, textarea, select, label')
            : null;
        setHoverTarget(target);
      },
      { passive: true }
    );

    document.addEventListener(
      'pointerout',
      (event) => {
        if (event.pointerType && event.pointerType !== 'mouse') return;
        const nextTarget =
          event.relatedTarget instanceof Element
            ? event.relatedTarget.closest('[data-hover], a, button, input, textarea, select, label')
            : null;
        setHoverTarget(nextTarget);
      },
      { passive: true }
    );

    document.addEventListener('mouseleave', () => {
      setHoverTarget(null);
      setVisible(false);
    });
  }

  function initializeHeroAnimation(prefersReducedMotion) {
    const heroElements = '#hero-eyebrow, #hero-title, #hero-sub, #hero-cta, #hero-meta, #hero-right';
    if (!prefersReducedMotion) {
      window.gsap
        .timeline({ delay: 0.3 })
        .to('#hero-eyebrow', { opacity: 1, y: 0, duration: 0.8, ease: 'power2.out' })
        .to('#hero-title', { opacity: 1, y: 0, duration: 1.2, ease: 'power3.out' }, '-=0.4')
        .to('#hero-sub', { opacity: 1, y: 0, duration: 0.9, ease: 'power2.out' }, '-=0.7')
        .to('#hero-cta', { opacity: 1, y: 0, duration: 0.8, ease: 'power2.out' }, '-=0.5')
        .to('#hero-meta', { opacity: 1, y: 0, duration: 0.8, ease: 'power2.out' }, '-=0.5')
        .to('#hero-right', { opacity: 1, y: 0, scale: 1, duration: 1.4, ease: 'expo.out' }, '-=1.4');
    } else {
      document.querySelectorAll(heroElements).forEach((element) => {
        element.style.opacity = '1';
        element.style.transform = 'none';
      });
    }
  }

  function initializeManifestoAnimation(prefersReducedMotion) {
    const setup = () => {
      const textElement = document.getElementById('manifesto-text');
      const sigElement = document.getElementById('manifesto-sig');
      if (!textElement) return;

      textElement.innerHTML = textElement.textContent
        .split(/(\s+)/)
        .map((part) => (part.trim() ? `<span class="word">${escapeHtml(part)}</span>` : part))
        .join('');

      if (!prefersReducedMotion) {
        window.gsap.to('#manifesto-text .word', {
          opacity: 1,
          filter: 'blur(0px)',
          stagger: 0.04,
          ease: 'sine.out',
          scrollTrigger: { trigger: '#manifesto-text', start: 'top 78%', end: 'center 55%', scrub: 1 },
        });
        if (sigElement) {
          window.gsap.to('#manifesto-sig', {
            opacity: 1,
            scrollTrigger: { trigger: '#manifesto-sig', start: 'top 85%', toggleActions: 'play none none reverse' },
          });
        }
      } else {
        document.querySelectorAll('#manifesto-text .word').forEach((word) => {
          word.style.opacity = '1';
          word.style.filter = 'none';
        });
        if (sigElement) sigElement.style.opacity = '1';
      }
    };

    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(setup);
    } else {
      setup();
    }
  }

  function initializeRitualReveal(prefersReducedMotion) {
    document.querySelectorAll('.ritual-step').forEach((step) => {
      if (prefersReducedMotion) {
        step.classList.add('is-in');
        return;
      }
      window.ScrollTrigger.create({
        trigger: step,
        start: 'top 80%',
        onEnter: () => step.classList.add('is-in'),
        onLeaveBack: () => step.classList.remove('is-in'),
      });
    });
  }

  function initializePreviewReveal(prefersReducedMotion) {
    document.querySelectorAll('.product-card').forEach((card, index) => {
      if (prefersReducedMotion) {
        card.classList.add('is-in');
        return;
      }
      window.ScrollTrigger.create({
        trigger: card,
        start: 'top 85%',
        onEnter: () => window.gsap.delayedCall(index * 0.12, () => card.classList.add('is-in')),
        onLeaveBack: () => card.classList.remove('is-in'),
      });
    });
  }

  function initializeHorizontalFormula(prefersReducedMotion) {
    const pinViewport = document.getElementById('pin-viewport');
    const pinStage = document.getElementById('pin-stage');
    const pinTrack = document.getElementById('pin-track');
    const pinBar = document.getElementById('pin-bar');
    if (!pinViewport || !pinStage || !pinTrack || !pinBar) return;

    function getScrollDistance() {
      return Math.max(0, pinTrack.scrollWidth - pinStage.clientWidth);
    }

    if (prefersReducedMotion) {
      pinStage.classList.add('is-scrollable');
      pinBar.style.width = '100%';
      return;
    }

    const mm = window.gsap.matchMedia();
    mm.add('(min-width: 1025px)', () => {
      const tween = window.gsap.to(pinTrack, {
        x: () => -getScrollDistance(),
        ease: 'none',
        scrollTrigger: {
          trigger: pinViewport,
          start: 'top top',
          end: () => `+=${getScrollDistance()}`,
          scrub: 0.7,
          pin: pinStage,
          anticipatePin: 1,
          invalidateOnRefresh: true,
          onUpdate: (self) => {
            pinBar.style.width = `${Math.round(self.progress * 100)}%`;
          },
        },
      });

      window.gsap.from('.formula-card', {
        opacity: 0,
        y: 40,
        duration: 0.8,
        stagger: 0.08,
        ease: 'power3.out',
        scrollTrigger: {
          trigger: '.formula',
          start: 'top 65%',
          once: true,
        },
      });

      window.ScrollTrigger.refresh();
      return () => {
        tween.scrollTrigger.kill();
        tween.kill();
        window.gsap.set(pinTrack, { clearProps: 'transform' });
        pinBar.style.width = '0%';
      };
    });

    mm.add('(max-width: 1024px)', () => {
      window.gsap.set(pinTrack, { clearProps: 'transform' });
      pinBar.style.width = '0%';
      return () => window.gsap.set(pinTrack, { clearProps: 'transform' });
    });

    window.addEventListener('load', () => window.ScrollTrigger.refresh(), { once: true });
  }

  function extractErrorMessage(data, fallback) {
    if (!data) return fallback;
    if (typeof data.detail === 'string' && data.detail.trim()) return data.detail;
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      const first = data.detail[0];
      if (first && typeof first.msg === 'string') return first.msg;
    }
    return fallback;
  }

  function initializeWaitlistForm() {
    const form = document.getElementById('waitlist-form');
    const email = document.getElementById('waitlist-email');
    const website = document.getElementById('waitlist-website');
    const consent = document.getElementById('waitlist-consent');
    const success = document.getElementById('waitlist-success');
    const note = document.getElementById('waitlist-note');
    if (!form || !email || !consent || !success || !note) return;

    const button = form.querySelector('button[type="submit"]');
    if (!button) return;

    const originalButtonHTML = button.innerHTML;
    const defaultNoteText = note.textContent || '↗ Pre-launch updates · No purchase required';
    let noteTimer = null;
    let successTimer = null;

    function showNote(message, isError, durationMs) {
      if (noteTimer) clearTimeout(noteTimer);
      note.textContent = message;
      note.classList.toggle('is-error', Boolean(isError));
      if (durationMs) {
        noteTimer = setTimeout(() => {
          note.textContent = defaultNoteText;
          note.classList.remove('is-error');
          noteTimer = null;
        }, durationMs);
      }
    }

    function showSuccess(message) {
      if (successTimer) clearTimeout(successTimer);
      success.textContent = message;
      success.classList.add('is-shown');
      successTimer = setTimeout(() => {
        success.classList.remove('is-shown');
        successTimer = null;
      }, 6000);
    }

    email.addEventListener('input', () => {
      email.removeAttribute('aria-invalid');
    });

    const urlParams = new URLSearchParams(window.location.search);
    const rawSource = urlParams.get('utm_source') || urlParams.get('ref') || urlParams.get('source') || null;
    const source = rawSource && /^[A-Za-z0-9._-]{1,64}$/.test(rawSource.trim()) ? rawSource.trim() : null;

    form.addEventListener('submit', async (event) => {
      event.preventDefault();

      const emailValue = email.value.trim();
      if (!emailValue || !email.checkValidity()) {
        email.setAttribute('aria-invalid', 'true');
        showNote('Please enter a valid email address.', true, 4500);
        email.focus();
        return;
      }

      if (!consent.checked) {
        showNote('Please agree to the Privacy Policy to continue.', true, 4500);
        consent.focus();
        return;
      }

      button.disabled = true;
      button.textContent = 'Sending…';

      try {
        const payload = { email: emailValue };
        if (source) payload.source = source;
        if (website && website.value) payload.website = website.value;

        const response = await fetch('/api/waitlist', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });

        let data = null;
        try {
          data = await response.json();
        } catch {
          data = null;
        }

        if (response.ok) {
          showSuccess(
            (data && data.message) || 'You are on the list. We will write when the first pour is ready.'
          );
          email.value = '';
          consent.checked = false;
          email.removeAttribute('aria-invalid');
        } else if (response.status === 409) {
          showSuccess(extractErrorMessage(data, 'You are already on the waitlist!'));
        } else if (response.status === 429) {
          showNote(
            extractErrorMessage(data, 'Too many requests. Please wait a moment and try again.'),
            true,
            6000
          );
        } else {
          showNote(
            extractErrorMessage(data, 'Something went wrong. Please try again.'),
            true,
            5000
          );
        }
      } catch {
        showNote('Unable to reach the server. Please try again later.', true, 5000);
      } finally {
        button.disabled = false;
        button.innerHTML = originalButtonHTML;
      }
    });
  }

  function initializeSectionAnimations(prefersReducedMotion) {
    if (prefersReducedMotion) return;
    const animations = [
      ['.feature-col', '.features-grid'],
      ['.ritual-head > *', '.ritual-head'],
      ['.testimonial .status-note > *', '.testimonial'],
      ['.newsletter-grid > *', '.newsletter'],
      ['.formula-head > *', '.formula-head'],
      ['.features-head > *', '.features-head'],
      ['.products-head > *', '.products-head'],
    ];
    animations.forEach(([target, trigger]) => {
      window.gsap.from(target, {
        opacity: 0,
        y: 30,
        duration: 1,
        stagger: 0.15,
        ease: 'power3.out',
        scrollTrigger: { trigger, start: 'top 75%' },
      });
    });
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(() => window.ScrollTrigger.refresh());
    }
  }
})();
