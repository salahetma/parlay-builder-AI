'use client';

import { useState } from 'react';
import {
    Card,
    Title,
    Text,
    TextInput,
    Button,
    Divider,
} from '@tremor/react';
import { Brain, Send, Loader2 } from 'lucide-react';
import { analysisApi, AnalysisResponse } from '@/lib/api';
import { logger } from '@/lib/logger';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

interface Message {
    role: 'user' | 'assistant';
    content: string;
    model?: string;
    latency?: number;
}

export default function AnalysisPage() {
    const [messages, setMessages] = useState<Message[]>([]);
    const [input, setInput] = useState('');
    const [loading, setLoading] = useState(false);

    const sendMessage = async () => {
        if (!input.trim() || loading) return;

        const userMessage = input.trim();
        setInput('');
        setMessages(prev => [...prev, { role: 'user', content: userMessage }]);
        setLoading(true);

        logger.info('💬 Sending chat message', { question: userMessage.substring(0, 50) });

        try {
            const response = await analysisApi.quickAnalysis(userMessage);
            console.log('📥 Raw API response:', response);
            console.log('📥 Response data:', response.data);
            const data = response.data as AnalysisResponse;
            console.log('📥 Parsed data:', data);
            console.log('📥 Analysis content:', data?.analysis);
            console.log('📥 Current messages count:', messages.length);

            logger.success('✅ AI response received', {
                model: data.model_used,
                latency: data.latency_ms,
                length: data.analysis?.length
            });

            setMessages(prev => {
                console.log('📥 Previous messages:', prev);
                const newMessages = [
                    ...prev,
                    {
                        role: 'assistant' as const,
                        content: data.analysis,
                        model: data.model_used,
                        latency: data.latency_ms,
                    },
                ];
                console.log('📥 New messages:', newMessages);
                return newMessages;
            });
        } catch (error: any) {
            logger.error('❌ AI chat error', error);

            let errorMessage = 'Sorry, I encountered an error. ';

            if (error.response) {
                // Server responded with error
                errorMessage += `Server error: ${error.response.data?.detail || error.response.statusText}`;
            } else if (error.request) {
                // No response received
                errorMessage += 'Cannot reach the backend. Make sure it\'s running on port 8000.';
            } else {
                // Request setup error
                errorMessage += 'Failed to send request. Check your connection.';
            }

            setMessages(prev => [
                ...prev,
                {
                    role: 'assistant',
                    content: errorMessage,
                },
            ]);
        } finally {
            setLoading(false);
        }
    };

    const handleKeyPress = (e: React.KeyboardEvent) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    };

    const exampleQuestions = [
        "Should I take LeBron James over 25.5 points tonight against the Warriors?",
        "What's a good SGP strategy for the Lakers vs Celtics game?",
        "Analyze Patrick Mahomes over 275.5 passing yards against the Bills",
        "What correlated props should I pair with Steph Curry over 4.5 threes?",
        "Is there value in taking the underdog ML in tonight's primetime game?",
    ];

    return (
        <div className="space-y-6 h-[calc(100vh-120px)] flex flex-col">
            <div>
                <Title>AI Analysis Chat</Title>
                <Text>Ask questions about props, parlays, and betting strategy</Text>
            </div>

            {/* Messages */}
            <Card className="flex-1 overflow-auto">
                {messages.length === 0 ? (
                    <div className="text-center py-8">
                        <Brain className="h-12 w-12 text-blue-500 mx-auto mb-4" />
                        <Title className="text-lg mb-2">Ask me anything about sports betting</Title>
                        <Text className="text-gray-500 mb-6">
                            I can analyze props, evaluate parlays, and provide betting insights
                        </Text>

                        <Divider>Try these examples</Divider>

                        <div className="space-y-2 mt-4">
                            {exampleQuestions.map((question, index) => (
                                <Button
                                    key={index}
                                    variant="light"
                                    className="w-full text-left justify-start"
                                    onClick={() => {
                                        setInput(question);
                                    }}
                                >
                                    {question}
                                </Button>
                            ))}
                        </div>
                    </div>
                ) : (
                    <div className="space-y-4">
                        {messages.map((message, index) => (
                            <div
                                key={index}
                                className={`flex ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}
                            >
                                <div
                                    className={`max-w-[80%] p-4 rounded-lg ${message.role === 'user'
                                        ? 'bg-blue-600 text-white'
                                        : 'bg-gray-100 text-gray-900'
                                        }`}
                                >
                                    {message.role === 'user' ? (
                                        <Text className="text-white whitespace-pre-wrap">
                                            {message.content}
                                        </Text>
                                    ) : (
                                        <div className="prose prose-sm max-w-none prose-headings:mt-3 prose-headings:mb-2 prose-p:my-2 prose-ul:my-2 prose-ol:my-2 prose-li:my-0.5 prose-pre:my-2">
                                            <ReactMarkdown
                                                remarkPlugins={[remarkGfm]}
                                                components={{
                                                    p: ({ node, ...props }) => <p className="whitespace-pre-wrap" {...props} />,
                                                    code: ({ node, className, ...props }) => {
                                                        const isInline = !className?.includes('language-');
                                                        return isInline ? (
                                                            <code className="bg-gray-200 px-1 py-0.5 rounded text-sm" {...props} />
                                                        ) : (
                                                            <code className="block bg-gray-800 text-white p-3 rounded whitespace-pre overflow-x-auto" {...props} />
                                                        );
                                                    }
                                                }}
                                            >
                                                {message.content}
                                            </ReactMarkdown>
                                        </div>
                                    )}
                                    {message.model && (
                                        <Text className="text-xs mt-2 opacity-70">
                                            {message.model} • {message.latency}ms
                                        </Text>
                                    )}
                                </div>
                            </div>
                        ))}
                        {loading && (
                            <div className="flex justify-start">
                                <div className="bg-gray-100 p-4 rounded-lg">
                                    <Loader2 className="h-5 w-5 animate-spin text-blue-600" />
                                </div>
                            </div>
                        )}
                    </div>
                )}
            </Card>

            {/* Input */}
            <Card>
                <div className="flex gap-2">
                    <TextInput
                        placeholder="Ask about props, parlays, or betting strategy..."
                        value={input}
                        onChange={(e) => setInput(e.target.value)}
                        onKeyPress={handleKeyPress}
                        className="flex-1"
                    />
                    <Button
                        icon={Send}
                        loading={loading}
                        disabled={!input.trim()}
                        onClick={sendMessage}
                    >
                        Send
                    </Button>
                </div>
            </Card>
        </div>
    );
}
