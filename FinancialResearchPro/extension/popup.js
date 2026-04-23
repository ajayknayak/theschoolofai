// Configuration and State
let config = {
    geminiKey: '',
    serperKey: '',
    geminiModel: 'gemini-1.5-flash'
};

let conversationHistory = [];

// DOM Elements
const companyInput = document.getElementById('company-name');
const optionButtons = document.querySelectorAll('.option-btn');
const statusContainer = document.getElementById('status-container');
const statusText = document.getElementById('status-text');
const resultContainer = document.getElementById('result-container');
const resultContent = document.getElementById('result-content');
const logsContent = document.getElementById('logs-content');
const settingsBtn = document.getElementById('settings-btn');
const settingsView = document.getElementById('settings-view');
const mainView = document.getElementById('main-view');
const backBtn = document.getElementById('back-btn');
const saveSettingsBtn = document.getElementById('save-settings');
const clearLogsBtn = document.getElementById('clear-logs');

// Initialize
chrome.storage.local.get(['geminiKey', 'serperKey', 'geminiModel'], (result) => {
    if (result.geminiKey) {
        config.geminiKey = result.geminiKey;
        document.getElementById('gemini-key').value = result.geminiKey;
    }
    if (result.serperKey) {
        config.serperKey = result.serperKey;
        document.getElementById('serper-key').value = result.serperKey;
    }
    if (result.geminiModel) {
        config.geminiModel = result.geminiModel;
        document.getElementById('gemini-model').value = result.geminiModel;
    }
});

// Event Listeners
settingsBtn.addEventListener('click', () => {
    mainView.classList.add('hidden');
    settingsView.classList.remove('hidden');
});

backBtn.addEventListener('click', () => {
    settingsView.classList.add('hidden');
    mainView.classList.remove('hidden');
});

saveSettingsBtn.addEventListener('click', () => {
    config.geminiKey = document.getElementById('gemini-key').value;
    config.serperKey = document.getElementById('serper-key').value;
    config.geminiModel = document.getElementById('gemini-model').value;

    chrome.storage.local.set(config, () => {
        alert('Settings saved!');
        settingsView.classList.add('hidden');
        mainView.classList.remove('hidden');
    });
});

clearLogsBtn.addEventListener('click', () => {
    logsContent.innerHTML = '';
});

document.getElementById('copy-btn').addEventListener('click', () => {
    const text = resultContent.innerText;
    navigator.clipboard.writeText(text).then(() => {
        const copyBtn = document.getElementById('copy-btn');
        const originalText = copyBtn.innerText;
        copyBtn.innerText = 'Copied!';
        setTimeout(() => copyBtn.innerText = originalText, 2000);
    });
});

optionButtons.forEach(btn => {
    btn.addEventListener('click', async () => {
        const company = companyInput.value.trim();
        const type = btn.dataset.type;

        if (!company) {
            alert('Please enter a company name.');
            return;
        }

        if (!config.geminiKey || !config.serperKey) {
            alert('Please configure API keys in settings.');
            return;
        }

        startAgent(company, type);
    });
});

// Agent Logic
async function startAgent(company, type) {
    // Reset UI
    resultContainer.classList.add('hidden');
    statusContainer.classList.remove('hidden');
    addLog(`Starting ${type} agent for ${company}...`);

    let prompt = "";
    if (type === 'overview') {
        prompt = `Please provide the overview and background history of ${company}. Keep it concise but informative (max 30 lines).`;
    } else if (type === 'news') {
        prompt = `Please provide the latest news about ${company} from the last 6 months. Use bullet points for key information. Keep it concise but informative (max 30 lines)`;
    } else if (type === 'research') {
        prompt = `Please provide a detailed financial research report for ${company}. Include revenue, profit/loss (last 5 years), market cap, and stock price prediction for the next 6 months. Keep it concise but informative (max 30 lines)`;
    }

    const systemPrompt = `You are a senior financial researcher AI agent specializing in ${company}.
    You have access to the tool: call_serper(query: str).
    
    You must respond in ONE of the following formats:
    
    If you want to use a tool:
    {"tool_name": "call_serper", "tool_arguments": {"query": "<search query>"}}

    If you want to give a final answer:
    {"answer": "<Your Final Answer in Markdown format>"}

    RULES:
    - Respond with ONLY the JSON. No other text. No code fences.
    - Always use call_serper for web searches.`;

    conversationHistory = [
        { role: 'user', content: `System: ${systemPrompt}\n\nUser: ${prompt}` }
    ];

    try {
        await runAgentLoop();
    } catch (error) {
        addLog(`Error: ${error.message}`, 'error');
        statusContainer.classList.add('hidden');
    }
}

async function runAgentLoop(maxIterations = 5) {
    for (let i = 0; i < maxIterations; i++) {
        addLog(`Iteration ${i + 1}: Thinking...`);
        statusText.innerText = `Iteration ${i + 1}: AI is thinking...`;

        const responseText = await callGemini(conversationHistory);
        addLog(`AI Response: ${responseText.substring(0, 100)}...`);

        let parsed;
        try {
            // Basic cleanup for messy JSON
            const jsonStr = responseText.match(/\{[\s\S]*\}/)?.[0] || responseText;
            parsed = JSON.parse(jsonStr);
        } catch (e) {
            addLog(`Parse error. Retrying...`, 'error');
            conversationHistory.push({ role: 'model', content: responseText });
            conversationHistory.push({ role: 'user', content: "Invalid JSON. Please respond with valid JSON only." });
            continue;
        }

        if (parsed.answer) {
            displayResult(parsed.answer);
            return;
        }

        if (parsed.tool_name === 'call_serper') {
            const query = parsed.tool_arguments.query;
            addLog(`Calling Serper: ${query}`);
            statusText.innerText = `Searching for: ${query}...`;

            const searchResult = await callSerper(query);
            addLog(`Serper returned data.`);

            conversationHistory.push({ role: 'model', content: responseText });
            conversationHistory.push({ role: 'user', content: `Tool Result: ${searchResult}` });
        } else {
            addLog(`Unexpected response format.`, 'error');
            break;
        }
    }

    addLog(`Reached max iterations.`, 'error');
    statusContainer.classList.add('hidden');
}

// API Calls
async function callGemini(messages) {
    const url = `https://generativelanguage.googleapis.com/v1beta/models/${config.geminiModel}:generateContent?key=${config.geminiKey}`;

    // Transform messages for Gemini API
    const contents = messages.map(m => ({
        role: m.role === 'user' ? 'user' : 'model',
        parts: [{ text: m.content }]
    }));

    const response = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ contents })
    });

    const data = await response.json();
    if (data.error) throw new Error(data.error.message);
    return data.candidates[0].content.parts[0].text;
}

async function callSerper(query) {
    const url = 'https://google.serper.dev/search';
    const response = await fetch(url, {
        method: 'POST',
        headers: {
            'X-API-KEY': config.serperKey,
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({ q: query })
    });

    const data = await response.json();
    // Return a simplified string for the LLM
    return JSON.stringify(data.organic.slice(0, 5).map(item => ({
        title: item.title,
        snippet: item.snippet,
        link: item.link
    })));
}

// Helper Functions
function addLog(message, type = 'info') {
    const div = document.createElement('div');
    div.className = `log-entry ${type}`;
    div.innerText = `> ${message}`;
    logsContent.appendChild(div);
    logsContent.scrollTop = logsContent.scrollHeight;
}

function displayResult(markdown) {
    statusContainer.classList.add('hidden');
    resultContainer.classList.remove('hidden');

    // Use marked.js to render markdown to HTML
    if (window.marked) {
        resultContent.innerHTML = marked.parse(markdown);
    } else {
        resultContent.innerText = markdown;
    }
}
