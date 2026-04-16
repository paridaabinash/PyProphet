// Elements
const chartContainer = document.getElementById('chart-container');
const chatFeed = document.getElementById('chat-feed');
const connectionStatus = document.getElementById('connection-status');
const statusDot = document.querySelector('.dot');

// 1. Initialize TradingView Lightweight Chart
const chart = LightweightCharts.createChart(chartContainer, {
    width: chartContainer.clientWidth,
    height: chartContainer.clientHeight,
    layout: {
        background: { type: 'solid', color: '#0F1219' },
        textColor: '#78909C',
    },
    grid: {
        vertLines: { color: '#263238' },
        horzLines: { color: '#263238' },
    },
    crosshair: {
        mode: LightweightCharts.CrosshairMode.Normal,
    },
    rightPriceScale: {
        borderColor: '#263238',
    },
    timeScale: {
        borderColor: '#263238',
        timeVisible: true,
    },
});

const candleSeries = chart.addCandlestickSeries({
    upColor: '#00E676',
    downColor: '#FF1744',
    borderDownColor: '#FF1744',
    borderUpColor: '#00E676',
    wickDownColor: '#FF1744',
    wickUpColor: '#00E676',
});

// Handle Window Resizing to keep 60/40 ratio perfectly crisp
window.addEventListener('resize', () => {
    chart.applyOptions({
        width: chartContainer.clientWidth,
        height: chartContainer.clientHeight,
    });
});

// 2. Fetch Historical Data (Last 300 1m candles for context)
async function fetchHistoricalData() {
    try {
        const response = await fetch('https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1m&limit=300');
        const data = await response.json();
        const formattedData = data.map(d => ({
            time: d[0] / 1000, // TV needs seconds
            open: parseFloat(d[1]),
            high: parseFloat(d[2]),
            low: parseFloat(d[3]),
            close: parseFloat(d[4])
        }));
        candleSeries.setData(formattedData);
    } catch (e) {
        console.error("Failed to load historical data", e);
    }
}

// 3. Connect to Binance Public WS for Live Ticks
const binanceWs = new WebSocket('wss://stream.binance.com:9443/ws/btcusdt@kline_1m');
binanceWs.onmessage = (event) => {
    const message = JSON.parse(event.data);
    const kline = message.k;
    candleSeries.update({
        time: kline.t / 1000,
        open: parseFloat(kline.o),
        high: parseFloat(kline.h),
        low: parseFloat(kline.l),
        close: parseFloat(kline.c)
    });
};

// 4. Connect to PyProphet Backend for Analysis Signals
const backendWs = new WebSocket(`ws://${window.location.host}/ws/dashboard`);

backendWs.onopen = () => {
    statusDot.classList.add('connected');
    connectionStatus.innerText = 'Connected: Listening for Signals';
};

backendWs.onclose = () => {
    statusDot.classList.remove('connected');
    connectionStatus.innerText = 'Disconnected. Retrying...';
};

backendWs.onmessage = (event) => {
    const payload = JSON.parse(event.data);

    // Draw the Lines directly on the chart
    drawAnalysisLines(payload);

    // Append the Chat Card to the UI
    appendAnalysisCard(payload);
};

// ============================================
// Core Execution Functions
// ============================================

function drawAnalysisLines(payload) {
    const { tp, sl, entry, direction } = payload;

    const lineColor = direction === 'LONG' ? '#00E676' : '#FF1744';

    // Entry Line
    candleSeries.createPriceLine({
        price: entry,
        color: '#ECEFF1',
        lineWidth: 2,
        lineStyle: LightweightCharts.LineStyle.Dotted,
        axisLabelVisible: true,
        title: `ENTRY (${direction})`,
    });

    // Take Profit Line
    candleSeries.createPriceLine({
        price: tp,
        color: '#00E676', // Always green for profit target
        lineWidth: 2,
        lineStyle: LightweightCharts.LineStyle.Solid,
        axisLabelVisible: true,
        title: 'TP',
    });

    // Stop Loss Line
    candleSeries.createPriceLine({
        price: sl,
        color: '#FF1744', // Always red for stop loss
        lineWidth: 2,
        lineStyle: LightweightCharts.LineStyle.Solid,
        axisLabelVisible: true,
        title: 'SL',
    });
}

function appendAnalysisCard(payload) {
    const { id, score, direction, tp, sl, entry, pair } = payload;

    const cardClass = direction === 'LONG' ? 'long' : 'short';
    const msgDiv = document.createElement('div');
    msgDiv.className = 'message system-message';

    msgDiv.innerHTML = `
        <div class="message-content ${cardClass}">
            <div class="analysis-header">
                <span>Signal Executed: ${pair}</span>
                <span class="analysis-badge ${cardClass}">${direction} ${score}/100</span>
            </div>
            <div class="analysis-details">
                <span>ENTRY : $${entry.toFixed(2)}</span>
                <span style="color: #00E676">T P : $${tp.toFixed(2)}</span>
                <span style="color: #FF1744">S L : $${sl.toFixed(2)}</span>
                <span style="margin-top: 5px; font-style: italic">ID: ${id}</span>
            </div>
        </div>
    `;

    chatFeed.appendChild(msgDiv);

    // Auto-scroll to the newest message
    chatFeed.scrollTop = chatFeed.scrollHeight;
}

// Bootstrap app
fetchHistoricalData();
