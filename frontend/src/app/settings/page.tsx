'use client';

import { useEffect, useState } from 'react';
import {
    Card,
    Title,
    Text,
    Button,
    TextInput,
    Select,
    SelectItem,
    Switch,
    Divider,
    Badge,
    Callout,
} from '@tremor/react';
import { Save, RefreshCw, AlertTriangle, CheckCircle } from 'lucide-react';
import { systemApi } from '@/lib/api';

interface Config {
    llm_provider: string;
    llm_model: string;
    odds_api_configured: boolean;
    groq_configured: boolean;
}

interface LLMStatus {
    provider: string;
    model: string;
    available: boolean;
    error?: string;
}

export default function SettingsPage() {
    const [config, setConfig] = useState<Config | null>(null);
    const [llmStatus, setLLMStatus] = useState<LLMStatus | null>(null);
    const [loading, setLoading] = useState(true);
    const [switching, setSwitching] = useState(false);
    const [selectedProvider, setSelectedProvider] = useState('ollama');

    const fetchData = async () => {
        setLoading(true);
        try {
            const [configRes, llmRes] = await Promise.all([
                systemApi.getConfig(),
                systemApi.llmStatus(),
            ]);
            setConfig(configRes.data);
            setLLMStatus(llmRes.data);
            setSelectedProvider(configRes.data.llm_provider);
        } catch (error) {
            console.error('Failed to fetch settings:', error);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        fetchData();
    }, []);

    const switchProvider = async () => {
        setSwitching(true);
        try {
            await systemApi.switchLLM(selectedProvider);
            await fetchData();
        } catch (error) {
            console.error('Failed to switch provider:', error);
        } finally {
            setSwitching(false);
        }
    };

    if (loading) {
        return (
            <div className="space-y-6">
                <Title>Settings</Title>
                <div className="animate-pulse space-y-4">
                    {[1, 2, 3].map((i) => (
                        <div key={i} className="h-32 bg-gray-200 rounded"></div>
                    ))}
                </div>
            </div>
        );
    }

    return (
        <div className="space-y-6">
            <div>
                <Title>Settings</Title>
                <Text>Configure your Parlay Builder AI</Text>
            </div>

            {/* LLM Configuration */}
            <Card>
                <Title className="text-base mb-4">LLM Configuration</Title>

                {/* Current Status */}
                <div className="mb-4">
                    {llmStatus?.available ? (
                        <Callout title="LLM Available" icon={CheckCircle} color="green">
                            {llmStatus.provider}/{llmStatus.model} is running and ready
                        </Callout>
                    ) : (
                        <Callout title="LLM Not Available" icon={AlertTriangle} color="red">
                            {llmStatus?.error || 'Could not connect to LLM provider'}
                        </Callout>
                    )}
                </div>

                <div className="space-y-4">
                    <div>
                        <Text className="mb-2">LLM Provider</Text>
                        <Select
                            value={selectedProvider}
                            onValueChange={setSelectedProvider}
                        >
                            <SelectItem value="ollama">
                                Ollama (Local) - Free, requires local setup
                            </SelectItem>
                            <SelectItem value="groq">
                                Groq (Cloud) - Fast, requires API key
                            </SelectItem>
                        </Select>
                    </div>

                    {selectedProvider === 'ollama' && (
                        <Callout title="Ollama Setup" color="blue">
                            <ol className="list-decimal list-inside space-y-1 text-sm">
                                <li>Install Ollama: brew install ollama</li>
                                <li>Start Ollama: ollama serve</li>
                                <li>Pull DeepSeek: ollama pull deepseek-r1:8b</li>
                            </ol>
                        </Callout>
                    )}

                    {selectedProvider === 'groq' && (
                        <Callout title="Groq Setup" color="blue">
                            <ol className="list-decimal list-inside space-y-1 text-sm">
                                <li>Get API key from console.groq.com</li>
                                <li>Add GROQ_API_KEY to backend/.env</li>
                                <li>Restart the backend server</li>
                            </ol>
                        </Callout>
                    )}

                    <Button
                        icon={RefreshCw}
                        loading={switching}
                        disabled={selectedProvider === config?.llm_provider}
                        onClick={switchProvider}
                    >
                        Switch to {selectedProvider === 'ollama' ? 'Ollama' : 'Groq'}
                    </Button>
                </div>
            </Card>

            {/* API Configuration */}
            <Card>
                <Title className="text-base mb-4">API Configuration</Title>

                <div className="space-y-4">
                    <div className="flex items-center justify-between p-3 bg-gray-50 rounded-lg">
                        <div>
                            <Text className="font-medium">The-Odds-API</Text>
                            <Text className="text-sm text-gray-500">Sports betting odds data</Text>
                        </div>
                        <Badge color={config?.odds_api_configured ? 'green' : 'red'}>
                            {config?.odds_api_configured ? 'Configured' : 'Not Configured'}
                        </Badge>
                    </div>

                    <div className="flex items-center justify-between p-3 bg-gray-50 rounded-lg">
                        <div>
                            <Text className="font-medium">Groq API</Text>
                            <Text className="text-sm text-gray-500">Cloud LLM fallback</Text>
                        </div>
                        <Badge color={config?.groq_configured ? 'green' : 'gray'}>
                            {config?.groq_configured ? 'Configured' : 'Optional'}
                        </Badge>
                    </div>
                </div>

                <Divider />

                <Callout title="Environment Variables" color="gray">
                    <Text className="text-sm mb-2">Edit backend/.env to configure:</Text>
                    <pre className="text-xs bg-gray-100 p-2 rounded overflow-x-auto">
                        {`ODDS_API_KEY=your_key_here
LLM_PROVIDER=ollama
OLLAMA_MODEL=deepseek-r1:8b
GROQ_API_KEY=your_key_here
GROQ_MODEL=llama-3.3-70b-versatile`}
                    </pre>
                </Callout>
            </Card>

            {/* Data Management */}
            <Card>
                <Title className="text-base mb-4">Data Management</Title>

                <div className="space-y-4">
                    <div className="flex items-center justify-between">
                        <div>
                            <Text className="font-medium">Local Database</Text>
                            <Text className="text-sm text-gray-500">SQLite database for caching odds and parlays</Text>
                        </div>
                        <Badge color="green">Active</Badge>
                    </div>

                    <Text className="text-sm text-gray-500">
                        Data is cached locally to minimize API calls. Free tier allows 500 requests/month.
                    </Text>
                </div>
            </Card>

            {/* About */}
            <Card>
                <Title className="text-base mb-4">About</Title>

                <div className="space-y-2">
                    <div className="flex justify-between">
                        <Text>Version</Text>
                        <Text className="font-mono">1.0.0</Text>
                    </div>
                    <div className="flex justify-between">
                        <Text>Backend</Text>
                        <Text className="font-mono">FastAPI + SQLite</Text>
                    </div>
                    <div className="flex justify-between">
                        <Text>Frontend</Text>
                        <Text className="font-mono">Next.js + Tremor</Text>
                    </div>
                    <div className="flex justify-between">
                        <Text>LLM</Text>
                        <Text className="font-mono">DeepSeek-R1 via Ollama</Text>
                    </div>
                </div>

                <Divider />

                <Text className="text-xs text-gray-500">
                    ⚠️ For personal use only. This is not financial advice. Gambling involves risk.
                </Text>
            </Card>
        </div>
    );
}
