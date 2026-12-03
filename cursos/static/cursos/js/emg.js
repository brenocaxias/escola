/* EMG — interações globais: menu mobile, alertas e reveal ao rolar. */
(function () {
    'use strict';

    // --- Menu mobile ---
    var toggle = document.querySelector('[data-nav-toggle]');
    var menu = document.getElementById('nav-menu');

    function setMenu(open) {
        if (!toggle || !menu) return;
        toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        toggle.setAttribute('aria-label', open ? 'Fechar menu' : 'Abrir menu');
        menu.classList.toggle('is-open', open);
    }

    if (toggle && menu) {
        toggle.addEventListener('click', function () {
            setMenu(toggle.getAttribute('aria-expanded') !== 'true');
        });
        // Fecha ao clicar num link âncora, ao apertar Esc ou ao clicar fora
        menu.addEventListener('click', function (e) {
            if (e.target.closest('a')) setMenu(false);
        });
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape' && menu.classList.contains('is-open')) {
                setMenu(false);
                toggle.focus();
            }
        });
        document.addEventListener('click', function (e) {
            if (menu.classList.contains('is-open') && !e.target.closest('.navbar')) setMenu(false);
        });
        window.matchMedia('(min-width: 960px)').addEventListener('change', function () { setMenu(false); });
    }

    // --- Alertas: fechar manualmente e auto-ocultar os de sucesso/info ---
    function dismiss(alert) {
        alert.classList.add('is-hiding');
        setTimeout(function () { alert.remove(); }, 300);
    }

    document.querySelectorAll('.alert').forEach(function (alert) {
        var close = alert.querySelector('.alert-close');
        if (close) close.addEventListener('click', function () { dismiss(alert); });
        if (alert.classList.contains('alert-success') || alert.classList.contains('alert-info')) {
            setTimeout(function () { if (document.body.contains(alert)) dismiss(alert); }, 6000);
        }
    });

    // --- Confirmação de exclusão: <form data-confirm="Mensagem"> ---
    // A mensagem vem de um atributo (texto puro), nunca de JS montado no template.
    var confirmDialog = document.getElementById('confirm-dialog');
    document.addEventListener('submit', function (e) {
        var form = e.target;
        if (!form.matches || !form.matches('form[data-confirm]') || form.dataset.confirmed === '1') return;
        e.preventDefault();
        var mensagem = form.getAttribute('data-confirm');

        if (!confirmDialog || typeof confirmDialog.showModal !== 'function') {
            if (window.confirm(mensagem)) { form.dataset.confirmed = '1'; form.submit(); }
            return;
        }
        confirmDialog.querySelector('[data-confirm-text]').textContent = mensagem;
        confirmDialog.returnValue = '';
        confirmDialog.showModal();
        confirmDialog.addEventListener('close', function onClose() {
            confirmDialog.removeEventListener('close', onClose);
            if (confirmDialog.returnValue === 'confirmar') {
                form.dataset.confirmed = '1';
                form.submit();
            }
        });
    });

    // --- Abas acessíveis: [data-tabs] com [role=tab] apontando para painéis ---
    document.querySelectorAll('[data-tabs]').forEach(function (lista) {
        var abas = Array.prototype.slice.call(lista.querySelectorAll('[role="tab"]'));
        function selecionar(aba, foco) {
            abas.forEach(function (a) {
                var ativa = a === aba;
                a.setAttribute('aria-selected', ativa ? 'true' : 'false');
                a.tabIndex = ativa ? 0 : -1;
                document.getElementById(a.getAttribute('aria-controls')).hidden = !ativa;
            });
            if (foco) aba.focus();
            history.replaceState(null, '', '#' + aba.dataset.hash);
        }
        abas.forEach(function (aba, i) {
            aba.addEventListener('click', function () { selecionar(aba, false); });
            aba.addEventListener('keydown', function (e) {
                var alvo = null;
                if (e.key === 'ArrowRight') alvo = abas[(i + 1) % abas.length];
                if (e.key === 'ArrowLeft') alvo = abas[(i - 1 + abas.length) % abas.length];
                if (e.key === 'Home') alvo = abas[0];
                if (e.key === 'End') alvo = abas[abas.length - 1];
                if (alvo) { e.preventDefault(); selecionar(alvo, true); }
            });
        });
        var inicial = abas.filter(function (a) { return '#' + a.dataset.hash === location.hash; })[0]
            || abas.filter(function (a) { return a.hasAttribute('data-default'); })[0]
            || abas[0];
        selecionar(inicial, false);
    });

    // --- Filtro rápido de tabela: <input data-table-filter="#id-da-tabela"> ---
    document.querySelectorAll('[data-table-filter]').forEach(function (campo) {
        var tabela = document.querySelector(campo.getAttribute('data-table-filter'));
        if (!tabela) return;
        var vazio = tabela.querySelector('[data-filter-empty]');
        campo.addEventListener('input', function () {
            var termo = campo.value.trim().toLowerCase();
            var visiveis = 0;
            tabela.querySelectorAll('tbody tr[data-filter-row]').forEach(function (tr) {
                var mostra = !termo || tr.textContent.toLowerCase().indexOf(termo) !== -1;
                tr.hidden = !mostra;
                if (mostra) visiveis++;
            });
            if (vazio) vazio.hidden = visiveis !== 0;
        });
    });

    // --- Prévia de imagem antes do upload: <input type=file data-preview-target="#img"> ---
    document.querySelectorAll('input[type="file"][data-preview-target]').forEach(function (input) {
        var img = document.querySelector(input.getAttribute('data-preview-target'));
        input.addEventListener('change', function () {
            var arquivo = input.files && input.files[0];
            if (!img) return;
            if (arquivo && arquivo.type.indexOf('image/') === 0) {
                img.src = URL.createObjectURL(arquivo);
                img.classList.add('is-visible');
            } else {
                img.removeAttribute('src');
                img.classList.remove('is-visible');
            }
        });
    });

    // --- Reveal ao rolar ---
    var items = document.querySelectorAll('[data-reveal]');
    if (!('IntersectionObserver' in window)) {
        items.forEach(function (el) { el.classList.add('is-visible'); });
        return;
    }
    var observer = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
            if (entry.isIntersecting) {
                entry.target.classList.add('is-visible');
                observer.unobserve(entry.target);
            }
        });
    }, { rootMargin: '0px 0px -10% 0px', threshold: 0.08 });
    items.forEach(function (el) { observer.observe(el); });
})();
