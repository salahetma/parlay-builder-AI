'use client';

import { useEffect, useState } from 'react';
import { Card, Flex, Text, Badge } from '@tremor/react';
import { CheckCircle, XCircle, AlertCircle } from 'lucide-react';
import { systemApi } from '@/lib/api';
import { logger } from '@/lib/logger';

interface HealthStatus {
    status: string;
    llm_provider: string;
    llm_model: string;
    llm_available: boolean;
    odds_api_configured: boolean;
}

export default function SystemStatus() {
    const [health, setHealth] = useState<HealthStatus | null>(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState<string | null>(null);

    useEffect(() => {
        const checkHealth = async () => {
            try {
                logger.debug('🏥 Checking system health');
                const response = await systemApi.health();
                setHealth(response.data);
                setError(null);
                logger.success('System health check successful', {
                    llm: `${response.data.llm_provider}/${response.data.llm_model}`,
                    llm_available: response.data.llm_available,
                    odds_api: response.data.odds_api_configured
                });
            } catch (err) {
                logger.error('❌ Backend health check failed', err);
                setError('Backend not reachable');
            } finally {
                setLoading(false);
            }
        };

        checkHealth();
        // Check every 30 seconds
        const interval = setInterval(checkHealth, 30000);
        return () => clearInterval(interval);
    }, []);

    if (loading) {
        return (
            <Card className="animate-pulse">
                <div className="h-6 bg-gray-200 rounded w-1/3"></div>
            </Card>
        );
    }

    if (error) {
        return (
            <Card decoration="left" decorationColor="red">
                <Flex justifyContent="start" className="gap-2">
                    <XCircle className="h-5 w-5 text-red-500" />
                    <Text className="font-medium text-red-600">{error}</Text>
                    <Text className="text-gray-500">- Start backend with: cd backend && uvicorn app.main:app --reload</Text>
                </Flex>
            </Card>
        );
    }

    return (
        <Card decoration="left" decorationColor={health?.llm_available ? 'green' : 'yellow'}>
            <Flex justifyContent="between" alignItems="center">
                <Flex justifyContent="start" className="gap-4">
                    <Flex justifyContent="start" className="gap-2">
                        {health?.llm_available ? (
                            <CheckCircle className="h-5 w-5 text-green-500" />
                        ) : (
                            <AlertCircle className="h-5 w-5 text-yellow-500" />
                        )}
                        <Text className="font-medium">
                            LLM: {health?.llm_provider}/{health?.llm_model}
                        </Text>
                    </Flex>

                    <Flex justifyContent="start" className="gap-2">
                        {health?.odds_api_configured ? (
                            <CheckCircle className="h-5 w-5 text-green-500" />
                        ) : (
                            <XCircle className="h-5 w-5 text-red-500" />
                        )}
                        <Text>Odds API</Text>
                    </Flex>
                </Flex>

                <Badge color={health?.status === 'healthy' ? 'green' : 'yellow'}>
                    {health?.status}
                </Badge>
            </Flex>

            {!health?.llm_available && (
                <Text className="mt-2 text-sm text-yellow-600">
                    ⚠️ Ollama not running. Start with: ollama serve && ollama pull deepseek-r1:8b
                </Text>
            )}
        </Card>
    );
}
