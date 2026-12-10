/** @typedef {{code:string,name:string}} Bank */
/** @typedef {{demo:boolean,invoice:string,qr_base64:string,exchangeRate:number|string,amountInSats:number,hash:string,expires_at?:string}} QuoteResponse */
/** @typedef {{state:'pending'|'processing'|'complete'|'unknown'|'expired'}} StatusResponse */

const screenForm     = document.getElementById('screen-form');
const screenConfirm  = document.getElementById('screen-confirm');
const screenCheckout = document.getElementById('screen-checkout');
const screenStatus   = document.getElementById('screen-status');

const form           = document.getElementById('payment-form');
const currencySelect = document.getElementById('currency');
const bankSelect     = document.getElementById('bankCode');
const accountInput   = document.getElementById('accountNumber');
const amountInput    = document.getElementById('amount');
const demoCheckbox   = document.getElementById('demoMode');
const btnVerify      = document.getElementById('btn-verify');
const errorMsg       = document.getElementById('error-msg');

const confirmName    = document.getElementById('confirm-name');
const confirmFiat    = document.getElementById('confirm-fiat');
const btnConfirmPay  = document.getElementById('btn-confirm-pay');
const btnBack        = document.getElementById('btn-back');

const resName        = document.getElementById('res-name');
const resFiat        = document.getElementById('res-fiat');
const resSats        = document.getElementById('res-sats');
const qrImage        = document.getElementById('qr-image');
const timerEl        = document.getElementById('timer');
const btnSimulate    = document.getElementById('btn-simulate');
const statusText     = document.querySelector('.status-text');
const btnCopyInvoice = document.getElementById('btn-copy-invoice');
const btnOpenWallet  = document.getElementById('btn-open-wallet');

const stepBtc        = document.getElementById('step-btc');
const stepConvert    = document.getElementById('step-convert');
const stepPaid       = document.getElementById('step-paid');
const successReceipt = document.getElementById('success-receipt');
const resRef         = document.getElementById('res-ref');

let pendingPayment = null;
let currentQuote   = null;
let pollInterval   = null;
let timerInterval  = null;
let bankAbortCtrl  = null;
const QUOTE_EXPIRY_SECONDS = 90;

const clearTimers = () => {
    if (pollInterval)  clearInterval(pollInterval);
    if (timerInterval) clearInterval(timerInterval);
    pollInterval = null; timerInterval = null;
};
const showError = (m) => { errorMsg.textContent = m; errorMsg.classList.remove('hidden'); };
const hideError = () => { errorMsg.textContent = ''; errorMsg.classList.add('hidden'); };
const showScreen = (screen) => {
    [screenForm, screenConfirm, screenCheckout, screenStatus].forEach(s => s.classList.add('hidden'));
    screen.classList.remove('hidden');
};

const loadBanks = async () => {
    if (bankAbortCtrl) bankAbortCtrl.abort();
    bankAbortCtrl = new AbortController();

    const currency = currencySelect.value;
    const isDemo = demoCheckbox ? demoCheckbox.checked : false;
    bankSelect.innerHTML = '<option value="">Loading banks…</option>';
    bankSelect.disabled = true;

    try {
        const res = await fetch(`/api/banks?currency=${currency}&demo=${isDemo}`, { signal: bankAbortCtrl.signal });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.error || data.message || 'Bank list request failed');
        }
        bankSelect.innerHTML = '<option value="">Select Bank/Provider</option>';
        /** @type {Bank[]} */ (data.data || []).forEach(b => {
            const code = b.nipBankCode ?? b.code;
            const name = b.bankName ?? b.name;
            if (!code || !name) return;
            const o = document.createElement('option');
            o.value = code;
            o.textContent = name;
            bankSelect.appendChild(o);
        });
        bankSelect.disabled = false;
    } catch (err) {
        if (err.name === 'AbortError') return;
        console.error('loadBanks failed', err);
        bankSelect.innerHTML = '<option value="">Error loading banks</option>';
        bankSelect.disabled = true;
        showError(err.message || 'Could not load bank list. Please refresh.');
    }
};

const handleFormSubmit = async (e) => {
    e.preventDefault();
    hideError();
    btnVerify.disabled = true;
    btnVerify.textContent = 'Verifying Account…';

    const payload = {
        currency: currencySelect.value,
        bankCode: bankSelect.value,
        accountNumber: accountInput.value.trim(),
        amount: amountInput.value,
        demo: demoCheckbox ? demoCheckbox.checked : false,
    };

    try {
        const res = await fetch('/api/verify-account', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || 'Account verification failed');

        const accountName = data.data.accountName;
        if (!accountName) throw new Error('Bank did not return a valid account name');

        pendingPayment = { ...payload, accountName };
        confirmName.textContent = accountName;
        confirmFiat.textContent = `${payload.amount} ${payload.currency}`;
        showScreen(screenConfirm);
    } catch (err) {
        showError(err.message || 'An unexpected error occurred.');
    } finally {
        btnVerify.disabled = false;
        btnVerify.textContent = 'Verify Supplier Account';
    }
};

const handleConfirmPay = async () => {
    if (!pendingPayment) return;
    hideError();
    btnConfirmPay.disabled = true;
    btnConfirmPay.textContent = 'Locking rate…';

    try {
        const res = await fetch('/api/quote', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(pendingPayment),
        });
        /** @type {QuoteResponse} */
        const quote = await res.json();
        if (!res.ok) throw new Error(quote.error || 'Failed to generate quote');

        currentQuote = quote;
        showCheckout(pendingPayment.accountName, pendingPayment.amount, pendingPayment.currency, quote);
    } catch (err) {
        showError(err.message);
        showScreen(screenForm);
    } finally {
        btnConfirmPay.disabled = false;
        btnConfirmPay.textContent = 'Confirm & Pay';
    }
};

const handleBack = () => {
    pendingPayment = null;
    showScreen(screenForm);
    hideError();
};

const showCheckout = (name, fiatAmount, currency, quote) => {
    showScreen(screenCheckout);
    resName.textContent = name;
    resFiat.textContent = `${fiatAmount} ${currency}`;
    resSats.textContent = quote.amountInSats.toLocaleString();
    qrImage.src = `data:image/png;base64,${quote.qr_base64}`;
    qrImage.style.opacity = '1';

    btnOpenWallet.href = `lightning:${quote.invoice}`;
    btnCopyInvoice.disabled = false;
    btnCopyInvoice.textContent = 'Copy Lightning Invoice';
    btnCopyInvoice.onclick = async () => {
        try {
            await navigator.clipboard.writeText(quote.invoice);
        } catch {
            const ta = document.createElement('textarea');
            ta.value = quote.invoice; document.body.appendChild(ta); ta.select();
            document.execCommand('copy'); document.body.removeChild(ta);
        }
        btnCopyInvoice.textContent = 'Copied!';
        setTimeout(() => { btnCopyInvoice.textContent = 'Copy Lightning Invoice'; }, 2000);
    };

    if (quote.demo) {
        btnSimulate.classList.remove('hidden');
        btnSimulate.disabled = false;
        btnSimulate.textContent = 'Simulate BTC Payment (Demo)';
        btnSimulate.onclick = async () => {
            btnSimulate.disabled = true;
            btnSimulate.textContent = 'Simulating…';
            try { await fetch(`/api/demo/pay/${quote.hash}`, { method: 'POST' }); }
            catch { btnSimulate.disabled = false; btnSimulate.textContent = 'Simulate BTC Payment (Demo)'; }
        };
    } else {
        btnSimulate.classList.add('hidden');
    }

    let timeLeft = QUOTE_EXPIRY_SECONDS;
    timerEl.textContent = timeLeft;
    timerEl.parentElement.classList.remove('hidden');
    timerInterval = setInterval(() => {
        timeLeft -= 1;
        timerEl.textContent = Math.max(0, timeLeft);
        if (timeLeft <= 0) {
            clearTimers();
            qrImage.style.opacity = '0.2';
            statusText.textContent = 'Quote expired. Please request a fresh rate.';
            statusText.style.color = '#d9534f';
            btnSimulate.disabled = true;
            btnCopyInvoice.disabled = true;
            btnOpenWallet.style.pointerEvents = 'none';
        }
    }, 1000);

    startPolling(quote.hash);
};

const startPolling = (txHash) => {
    let consecutiveErrors = 0;
    pollInterval = setInterval(async () => {
        try {
            const res = await fetch(`/api/status/${txHash}`);
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            /** @type {StatusResponse} */
            const data = await res.json();
            consecutiveErrors = 0;

            if (data.state === 'processing') {
                showScreen(screenStatus);
                stepBtc.classList.add('done'); stepBtc.textContent = '✓ BTC Received';
                stepConvert.classList.add('active'); stepConvert.textContent = 'Converting to Fiat…';
            } else if (data.state === 'complete') {
                clearTimers();
                showScreen(screenStatus);
                stepBtc.classList.add('done'); stepBtc.textContent = '✓ BTC Received';
                stepConvert.classList.remove('active');
                stepConvert.classList.add('done'); stepConvert.textContent = '✓ Converted';
                stepPaid.classList.add('done'); stepPaid.textContent = '✓ Paid to Supplier Bank';
                successReceipt.classList.remove('hidden');
                resRef.textContent = txHash;
            } else if (data.state === 'expired') {
                clearTimers();
                statusText.textContent = 'Invoice expired. Please start over.';
                statusText.style.color = '#d9534f';
            }
        } catch (err) {
            consecutiveErrors += 1;
            console.warn(`Poll attempt ${consecutiveErrors} failed`, err);
            if (consecutiveErrors >= 20) clearTimers();
        }
    }, 3000);
};

currencySelect.addEventListener('change', () => {
    document.getElementById('currency-label').textContent = currencySelect.value;
    loadBanks();
});
if (demoCheckbox) demoCheckbox.addEventListener('change', loadBanks);
form.addEventListener('submit', handleFormSubmit);
btnConfirmPay.addEventListener('click', handleConfirmPay);
btnBack.addEventListener('click', handleBack);

loadBanks();