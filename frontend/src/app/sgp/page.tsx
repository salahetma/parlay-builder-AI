'use client';

import { useState, useEffect } from 'react';
import { useSearchParams } from 'next/navigation';
import {
    Card,
    Title,
    Text,
    Button,
    Badge,
    Select,
    SelectItem,
    NumberInput,
    TextInput,
    Divider,
    Dialog,
    DialogPanel,
} from '@tremor/react';
import { Plus, Trash2, Brain, Zap, Save, Sparkles, X, ChevronRight, TrendingUp, Shield, Target } from 'lucide-react';
import { gamesApi, propsApi, analysisApi, parlaysApi, Game, PlayerProp, ParlayLeg, AnalysisResponse, SGPSuggestion, AutoSGPResponse } from '@/lib/api';
import { logger } from '@/lib/logger';

interface SGPLeg {
    id: string;
    type: 'spread' | 'moneyline' | 'total' | 'prop';
    selection: string;
    odds: number;
    player_name?: string;
    prop_market?: string;
    prop_line?: number;
    prop_side?: 'over' | 'under';
}

export default function SGPBuilderPage() {
    const searchParams = useSearchParams();
    const gameIdParam = searchParams.get('game');
    const autoSuggestionsParam = searchParams.get('autoSuggestions');

    const [games, setGames] = useState<Game[]>([]);
    const [selectedGame, setSelectedGame] = useState<Game | null>(null);
    const [availableProps, setAvailableProps] = useState<PlayerProp[]>([]);
    const [legs, setLegs] = useState<SGPLeg[]>([]);
    const [stake, setStake] = useState<number>(10);
    const [parlayName, setParlayName] = useState('');
    const [loading, setLoading] = useState(true);
    const [analyzing, setAnalyzing] = useState(false);
    const [saving, setSaving] = useState(false);
    const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null);

    // Auto-generate SGP state
    const [showAutoGenerate, setShowAutoGenerate] = useState(false);
    const [autoGenerating, setAutoGenerating] = useState(false);
    const [sgpSuggestions, setSgpSuggestions] = useState<SGPSuggestion[]>([]);
    const [autoGenConfig, setAutoGenConfig] = useState({
        targetOdds: 400,
        numLegs: 3,
        numParlays: 3,
        riskTolerance: 'moderate' as 'conservative' | 'moderate' | 'aggressive',
        autoSyncProps: true,
        useConsensus: false,  // Multi-model consensus (slow mode)
    });

    useEffect(() => {
        const fetchGames = async () => {
            try {
                const response = await gamesApi.getGames();
                setGames(response.data);

                if (gameIdParam) {
                    const game = response.data.find(g => g.id === gameIdParam);
                    if (game) setSelectedGame(game);
                }
            } catch (error) {
                console.error('Failed to fetch games:', error);
            } finally {
                setLoading(false);
            }
        };

        fetchGames();
    }, [gameIdParam]);

    // Load suggestions from sessionStorage (from Quick SGP on dashboard)
    useEffect(() => {
        if (autoSuggestionsParam === 'true') {
            const storedSuggestions = sessionStorage.getItem('sgpSuggestions');
            if (storedSuggestions) {
                try {
                    const suggestions = JSON.parse(storedSuggestions) as SGPSuggestion[];
                    setSgpSuggestions(suggestions);
                    sessionStorage.removeItem('sgpSuggestions');
                    logger.info('📦 Loaded SGP suggestions from session', { count: suggestions.length });
                } catch (error) {
                    logger.error('Failed to parse stored suggestions', error);
                }
            }
        }
    }, [autoSuggestionsParam]);

    useEffect(() => {
        const fetchProps = async () => {
            if (!selectedGame) {
                setAvailableProps([]);
                return;
            }
            try {
                const response = await propsApi.getGameProps(selectedGame.id);
                setAvailableProps(response.data);
            } catch (error) {
                console.error('Failed to fetch props:', error);
            }
        };

        fetchProps();
    }, [selectedGame]);

    const addLeg = (type: SGPLeg['type']) => {
        const newLeg: SGPLeg = {
            id: Math.random().toString(36).substr(2, 9),
            type,
            selection: '',
            odds: -110,
        };
        setLegs([...legs, newLeg]);
    };

    const updateLeg = (id: string, updates: Partial<SGPLeg>) => {
        setLegs(legs.map(leg => leg.id === id ? { ...leg, ...updates } : leg));
    };

    const removeLeg = (id: string) => {
        setLegs(legs.filter(leg => leg.id !== id));
    };

    const addPropFromList = (prop: PlayerProp, side: 'over' | 'under') => {
        const newLeg: SGPLeg = {
            id: Math.random().toString(36).substr(2, 9),
            type: 'prop',
            selection: `${prop.player_name} ${side} ${prop.line} ${prop.market}`,
            odds: side === 'over' ? prop.over_price : prop.under_price,
            player_name: prop.player_name,
            prop_market: prop.market,
            prop_line: prop.line,
            prop_side: side,
        };
        setLegs([...legs, newLeg]);
    };

    const calculateTotalOdds = () => {
        if (legs.length === 0) return 0;

        // Convert American odds to decimal, multiply, convert back
        const decimalOdds = legs.map(leg => {
            if (leg.odds > 0) {
                return (leg.odds / 100) + 1;
            } else {
                return (100 / Math.abs(leg.odds)) + 1;
            }
        });

        const totalDecimal = decimalOdds.reduce((a, b) => a * b, 1);

        // Convert back to American
        if (totalDecimal >= 2) {
            return Math.round((totalDecimal - 1) * 100);
        } else {
            return Math.round(-100 / (totalDecimal - 1));
        }
    };

    const calculatePayout = () => {
        const totalOdds = calculateTotalOdds();
        if (totalOdds > 0) {
            return stake * (totalOdds / 100) + stake;
        } else {
            return stake * (100 / Math.abs(totalOdds)) + stake;
        }
    };

    const analyzeParlay = async () => {
        if (!selectedGame || legs.length === 0) return;

        logger.info('🎯 Starting SGP analysis', {
            game: `${selectedGame.away_team} @ ${selectedGame.home_team}`,
            legs: legs.length,
            totalOdds: calculateTotalOdds()
        });

        setAnalyzing(true);
        setAnalysis(null);

        try {
            const response = await analysisApi.analyzeSGP({
                home_team: selectedGame.home_team,
                away_team: selectedGame.away_team,
                commence_time: selectedGame.commence_time,
                legs: legs.map(leg => ({
                    bet_type: leg.type,
                    selection: leg.selection,
                    odds: leg.odds,
                    player_name: leg.player_name,
                    prop_type: leg.prop_market,
                    line: leg.prop_line,
                })),
                sport: selectedGame.sport_key.includes('basketball') ? 'nba' : 'nfl',
            });

            setAnalysis(response.data);
            logger.success('✅ SGP analysis complete', {
                probability: response.data.probability,
                recommendation: response.data.recommendation
            });
        } catch (error) {
            logger.error('❌ SGP analysis failed', error);
        } finally {
            setAnalyzing(false);
        }
    };

    const saveParlay = async () => {
        if (legs.length === 0) return;

        logger.info('💾 Saving parlay', { legs: legs.length, stake });
        setSaving(true);

        try {
            const parlayLegs: ParlayLeg[] = legs.map(leg => ({
                game_id: selectedGame?.id,
                bet_type: leg.type,
                selection: leg.selection,
                odds: leg.odds,
                player_name: leg.player_name,
                prop_market: leg.prop_market,
                prop_line: leg.prop_line,
                prop_side: leg.prop_side,
                ai_probability: analysis?.probability,
                ai_reasoning: analysis?.analysis,
            }));

            await parlaysApi.createParlay({
                name: parlayName || `SGP ${selectedGame?.away_team} @ ${selectedGame?.home_team}`,
                stake,
                legs: parlayLegs,
            });

            logger.success('✅ Parlay saved successfully');

            // Reset form
            setLegs([]);
            setParlayName('');
            setAnalysis(null);
            alert('Parlay saved successfully!');
        } catch (error) {
            logger.error('❌ Failed to save parlay', error);
            alert('Failed to save parlay');
        } finally {
            setSaving(false);
        }
    };

    const formatOdds = (odds: number) => {
        return odds > 0 ? `+${odds}` : odds.toString();
    };

    const calculatePayoutFromOdds = (odds: number, stake: number) => {
        // Calculate total payout (stake + profit) from American odds
        if (odds > 0) {
            // Positive odds: profit = stake * (odds / 100)
            return stake + (stake * (odds / 100));
        } else if (odds < 0) {
            // Negative odds: profit = stake * (100 / |odds|)
            return stake + (stake * (100 / Math.abs(odds)));
        }
        return stake; // Even odds
    };

    // Auto-generate SGP with AI
    const autoGenerateSGP = async (quickGenerate = false) => {
        if (!selectedGame) return;

        logger.info('🤖 Auto-generating SGP suggestions', {
            game: `${selectedGame.away_team} @ ${selectedGame.home_team}`,
            config: quickGenerate ? 'Quick Generate (defaults)' : autoGenConfig,
        });

        setAutoGenerating(true);
        setSgpSuggestions([]);

        try {
            const response = await analysisApi.generateSGP({
                game_id: selectedGame.id,
                target_odds: quickGenerate ? 400 : autoGenConfig.targetOdds,
                num_legs: quickGenerate ? 3 : autoGenConfig.numLegs,
                num_parlays: quickGenerate ? 3 : autoGenConfig.numParlays,
                risk_tolerance: quickGenerate ? 'moderate' : autoGenConfig.riskTolerance,
                auto_sync_props: autoGenConfig.autoSyncProps,
                use_consensus: quickGenerate ? false : autoGenConfig.useConsensus,
            });

            const suggestions = response.data.suggestions;
            const savedCount = response.data.saved_count || 0;
            console.log('📊 Setting SGP suggestions:', suggestions);
            console.log('📊 Suggestions length:', suggestions?.length);
            console.log('💾 Saved count:', savedCount);
            setSgpSuggestions(suggestions);
            logger.success('✅ SGP suggestions generated', {
                count: suggestions?.length || 0,
                propsAvailable: response.data.props_available,
                latency: response.data.latency_ms,
                savedToDatabase: savedCount,
            });

            // Show success message with saved count
            if (savedCount > 0) {
                console.log(`💾 ${savedCount} SGPs saved to My Parlays!`);
            }

            if (!quickGenerate) {
                setShowAutoGenerate(false);
            }
        } catch (error) {
            logger.error('❌ Failed to auto-generate SGP', error);
            alert('Failed to generate SGP suggestions. Please try again.');
        } finally {
            setAutoGenerating(false);
        }
    };

    // Apply a suggestion to the legs
    const applySuggestion = (suggestion: SGPSuggestion) => {
        logger.info('📋 Applying SGP suggestion', { name: suggestion.name, legs: suggestion.legs.length });

        const newLegs: SGPLeg[] = suggestion.legs.map(leg => ({
            id: Math.random().toString(36).substr(2, 9),
            type: 'prop' as const,
            selection: `${leg.player_name} ${leg.side} ${leg.line} ${leg.market}`,
            odds: leg.odds,
            player_name: leg.player_name,
            prop_market: leg.market,
            prop_line: leg.line,
            prop_side: leg.side.toLowerCase() as 'over' | 'under',
        }));

        setLegs(newLegs);
        setSgpSuggestions([]);
    };

    // Get risk level color and icon
    const getRiskDisplay = (level: string) => {
        switch (level.toLowerCase()) {
            case 'conservative':
                return { color: 'green' as const, icon: Shield, label: 'Conservative' };
            case 'aggressive':
                return { color: 'red' as const, icon: TrendingUp, label: 'Aggressive' };
            default:
                return { color: 'yellow' as const, icon: Target, label: 'Moderate' };
        }
    };

    if (loading) {
        return (
            <div className="space-y-6">
                <Title>SGP Builder</Title>
                <div className="animate-pulse h-96 bg-gray-200 rounded"></div>
            </div>
        );
    }

    return (
        <div className="space-y-6">
            <div>
                <Title>Same-Game Parlay Builder</Title>
                <Text>Build and analyze SGPs with AI-powered correlation detection</Text>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                {/* Left: Game Selection & Props */}
                <div className="lg:col-span-2 space-y-6">
                    {/* Game Selector */}
                    <Card>
                        <Title className="text-base mb-4">Select Game</Title>
                        <Select
                            value={selectedGame?.id || ''}
                            onValueChange={(value) => {
                                // Only clear state if actually changing games
                                if (value !== selectedGame?.id) {
                                    const game = games.find(g => g.id === value);
                                    setSelectedGame(game || null);
                                    setLegs([]);
                                    setAnalysis(null);
                                    setSgpSuggestions([]);
                                }
                            }}
                            placeholder="Choose a game..."
                        >
                            {games.map(game => (
                                <SelectItem key={game.id} value={game.id}>
                                    {game.away_team} @ {game.home_team} ({game.sport_key.includes('nba') ? 'NBA' : 'NFL'})
                                </SelectItem>
                            ))}
                        </Select>

                        {/* Auto-Generate Buttons */}
                        {selectedGame && (
                            <div className="flex gap-2 mt-4">
                                <Button
                                    icon={Sparkles}
                                    loading={autoGenerating}
                                    disabled={autoGenerating}
                                    onClick={() => autoGenerateSGP(true)}
                                    className="flex-1 bg-purple-600 text-white hover:bg-purple-700"
                                >
                                    {autoGenerating ? 'Generating...' : 'Quick Generate'}
                                </Button>
                                <Button
                                    icon={Zap}
                                    variant="secondary"
                                    disabled={autoGenerating}
                                    onClick={() => setShowAutoGenerate(true)}
                                >
                                    Configure
                                </Button>
                            </div>
                        )}
                    </Card>

                    {/* Generating Indicator */}
                    {autoGenerating && (
                        <Card className="bg-gradient-to-br from-purple-100 to-blue-100 border-purple-300">
                            <div className="flex items-center gap-4 py-4">
                                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-purple-600"></div>
                                <div className="flex-1">
                                    <Title className="text-base text-purple-900 mb-1">AI is Analyzing...</Title>
                                    <Text className="text-sm text-purple-700">
                                        Evaluating {selectedGame?.away_team} @ {selectedGame?.home_team} • Analyzing correlations and generating optimal SGP suggestions
                                    </Text>
                                </div>
                            </div>
                        </Card>
                    )}

                    {/* SGP Suggestions */}
                    {sgpSuggestions.length > 0 && (
                        <Card className="bg-gradient-to-br from-purple-50 to-pink-50 border-purple-200">
                            <div className="flex items-center justify-between mb-4">
                                <div className="flex items-center gap-2">
                                    <Sparkles className="h-5 w-5 text-purple-600" />
                                    <Title className="text-base text-purple-900">AI Suggestions ({sgpSuggestions.length})</Title>
                                    {sgpSuggestions.some(s => s.id) && (
                                        <Badge color="green" size="sm">
                                            💾 Auto-saved to My Parlays
                                        </Badge>
                                    )}
                                </div>
                                <div className="flex items-center gap-2">
                                    {sgpSuggestions.some(s => s.id) && (
                                        <a href="/parlays" className="text-xs text-purple-600 hover:underline">
                                            View in My Parlays →
                                        </a>
                                    )}
                                    <Button
                                        size="xs"
                                        variant="light"
                                        icon={X}
                                        onClick={() => setSgpSuggestions([])}
                                    >
                                        Clear
                                    </Button>
                                </div>
                            </div>

                            <div className="space-y-4">
                                {sgpSuggestions.map((suggestion, idx) => {
                                    const risk = getRiskDisplay(suggestion.risk_level);
                                    const RiskIcon = risk.icon;

                                    return (
                                        <div key={idx} className="bg-white rounded-lg p-4 border border-purple-100 shadow-sm">
                                            <div className="flex items-center justify-between mb-3">
                                                <div className="flex items-center gap-2">
                                                    <RiskIcon className="h-4 w-4" />
                                                    <Text className="font-semibold">{suggestion.name}</Text>
                                                    {suggestion.id && (
                                                        <Badge color="green" size="xs">
                                                            💾 Saved #{suggestion.id}
                                                        </Badge>
                                                    )}
                                                    {suggestion.vote_count && suggestion.vote_count >= 3 && (
                                                        <Badge color="purple" size="xs">
                                                            ✓ {suggestion.vote_count}/5 models agree
                                                        </Badge>
                                                    )}
                                                </div>
                                                <Badge color={risk.color} size="sm">
                                                    {risk.label}
                                                </Badge>
                                            </div>

                                            <div className="space-y-1 mb-3">
                                                {suggestion.legs.map((leg, legIdx) => (
                                                    <div key={legIdx} className="flex justify-between text-sm">
                                                        <Text className="text-gray-600">
                                                            {leg.player_name} {leg.side} {leg.line} {leg.market}
                                                        </Text>
                                                        <Text className="font-mono">{formatOdds(leg.odds)}</Text>
                                                    </div>
                                                ))}
                                            </div>

                                            <div className="flex items-center justify-between pt-2 border-t">
                                                <div className="flex gap-4">
                                                    <div>
                                                        <Text className="text-xs text-gray-500">Combined Odds</Text>
                                                        <Text className="font-bold text-green-600">
                                                            {formatOdds(suggestion.combined_odds)}
                                                        </Text>
                                                    </div>
                                                    <div>
                                                        <Text className="text-xs text-gray-500">Win Prob</Text>
                                                        <Text className="font-bold">
                                                            {(suggestion.win_probability * 100).toFixed(1)}%
                                                        </Text>
                                                    </div>
                                                    <div>
                                                        <Text className="text-xs text-gray-500">$10 Pays</Text>
                                                        <Text className="font-bold text-green-600">
                                                            ${calculatePayoutFromOdds(suggestion.combined_odds, 10).toFixed(2)}
                                                        </Text>
                                                    </div>
                                                </div>
                                                <Button
                                                    size="xs"
                                                    icon={ChevronRight}
                                                    iconPosition="right"
                                                    onClick={() => applySuggestion(suggestion)}
                                                >
                                                    Apply
                                                </Button>
                                            </div>

                                            {suggestion.reasoning && (
                                                <div className="mt-3 p-3 bg-blue-50 rounded-lg border border-blue-100">
                                                    <div className="flex items-start gap-2">
                                                        <span className="text-blue-500 text-sm">🧠</span>
                                                        <div>
                                                            <Text className="text-xs font-semibold text-blue-700 mb-1">AI Reasoning</Text>
                                                            <Text className="text-sm text-blue-900">
                                                                {suggestion.reasoning}
                                                            </Text>
                                                        </div>
                                                    </div>
                                                </div>
                                            )}
                                        </div>
                                    );
                                })}
                            </div>
                        </Card>
                    )}

                    {/* Add Legs */}
                    {selectedGame && (
                        <Card>
                            <Title className="text-base mb-4">Add Bet Legs</Title>
                            <div className="flex gap-2 mb-4">
                                <Button size="xs" icon={Plus} onClick={() => addLeg('moneyline')}>
                                    Moneyline
                                </Button>
                                <Button size="xs" icon={Plus} onClick={() => addLeg('spread')}>
                                    Spread
                                </Button>
                                <Button size="xs" icon={Plus} onClick={() => addLeg('total')}>
                                    Total
                                </Button>
                                <Button size="xs" icon={Plus} onClick={() => addLeg('prop')}>
                                    Player Prop
                                </Button>
                            </div>

                            {/* Legs List */}
                            {legs.length > 0 && (
                                <div className="space-y-3">
                                    {legs.map((leg, index) => (
                                        <div key={leg.id} className="flex gap-3 items-center p-3 bg-gray-50 rounded-lg">
                                            <Badge color="blue">{index + 1}</Badge>
                                            <Badge>{leg.type}</Badge>
                                            <TextInput
                                                className="flex-1"
                                                placeholder="Selection (e.g., Lakers -5.5)"
                                                value={leg.selection}
                                                onChange={(e) => updateLeg(leg.id, { selection: e.target.value })}
                                            />
                                            <NumberInput
                                                className="w-28"
                                                placeholder="Odds"
                                                value={leg.odds}
                                                onValueChange={(val) => updateLeg(leg.id, { odds: val || -110 })}
                                                min={-100000}
                                                max={100000}
                                                enableStepper={false}
                                            />
                                            <Button
                                                size="xs"
                                                variant="light"
                                                color="red"
                                                icon={Trash2}
                                                onClick={() => removeLeg(leg.id)}
                                            />
                                        </div>
                                    ))}
                                </div>
                            )}
                        </Card>
                    )}

                    {/* Available Props */}
                    {selectedGame && availableProps.length > 0 && (
                        <Card>
                            <Title className="text-base mb-4">Quick Add Props</Title>
                            <div className="space-y-2 max-h-64 overflow-y-auto">
                                {availableProps.slice(0, 20).map(prop => (
                                    <div key={prop.id} className="flex justify-between items-center p-2 hover:bg-gray-50 rounded">
                                        <div>
                                            <Text className="font-medium">{prop.player_name}</Text>
                                            <Text className="text-xs text-gray-500">
                                                {prop.market}: {prop.line}
                                            </Text>
                                        </div>
                                        <div className="flex gap-2">
                                            <Button
                                                size="xs"
                                                variant="secondary"
                                                onClick={() => addPropFromList(prop, 'over')}
                                            >
                                                O {formatOdds(prop.over_price)}
                                            </Button>
                                            <Button
                                                size="xs"
                                                variant="secondary"
                                                onClick={() => addPropFromList(prop, 'under')}
                                            >
                                                U {formatOdds(prop.under_price)}
                                            </Button>
                                        </div>
                                    </div>
                                ))}
                            </div>
                        </Card>
                    )}
                </div>

                {/* Right: Summary & Analysis */}
                <div className="space-y-6">
                    {/* Parlay Summary */}
                    <Card>
                        <Title className="text-base mb-4">Parlay Summary</Title>

                        <div className="space-y-4">
                            <TextInput
                                placeholder="Parlay name (optional)"
                                value={parlayName}
                                onChange={(e) => setParlayName(e.target.value)}
                            />

                            <div>
                                <Text className="mb-1">Stake ($)</Text>
                                <NumberInput
                                    value={stake}
                                    onValueChange={(val) => setStake(val || 10)}
                                    min={1}
                                />
                            </div>

                            <Divider />

                            <div className="space-y-2">
                                <div className="flex justify-between">
                                    <Text>Legs</Text>
                                    <Text className="font-bold">{legs.length}</Text>
                                </div>
                                <div className="flex justify-between">
                                    <Text>Total Odds</Text>
                                    <Text className="font-bold">{formatOdds(calculateTotalOdds())}</Text>
                                </div>
                                <div className="flex justify-between">
                                    <Text>Potential Payout</Text>
                                    <Text className="font-bold text-green-600">${calculatePayout().toFixed(2)}</Text>
                                </div>
                            </div>

                            <Divider />

                            <div className="space-y-2">
                                <Button
                                    icon={Brain}
                                    loading={analyzing}
                                    disabled={legs.length < 2}
                                    onClick={analyzeParlay}
                                    className="w-full"
                                >
                                    Analyze with AI
                                </Button>
                                <Button
                                    icon={Save}
                                    variant="secondary"
                                    loading={saving}
                                    disabled={legs.length === 0}
                                    onClick={saveParlay}
                                    className="w-full"
                                >
                                    Save Parlay
                                </Button>
                            </div>
                        </div>
                    </Card>

                    {/* AI Analysis */}
                    {analysis && (
                        <Card className="bg-gradient-to-br from-blue-50 to-purple-50 border-blue-200">
                            <div className="flex items-center gap-2 mb-3">
                                <Zap className="h-5 w-5 text-blue-600" />
                                <Title className="text-base text-blue-900">AI Analysis</Title>
                            </div>

                            {analysis.probability && (
                                <div className="mb-3">
                                    <Badge color={analysis.probability > 0.4 ? 'green' : analysis.probability > 0.2 ? 'yellow' : 'red'} size="lg">
                                        {(analysis.probability * 100).toFixed(1)}% estimated probability
                                    </Badge>
                                </div>
                            )}

                            <Text className="text-gray-700 whitespace-pre-wrap text-sm">
                                {analysis.analysis}
                            </Text>

                            {analysis.recommendation && (
                                <div className="mt-3 p-2 bg-white rounded border">
                                    <Text className="font-medium text-sm">Recommendation:</Text>
                                    <Text className="text-sm">{analysis.recommendation}</Text>
                                </div>
                            )}

                            <Text className="text-xs text-gray-500 mt-3">
                                Model: {analysis.model_used} | Latency: {analysis.latency_ms}ms
                            </Text>
                        </Card>
                    )}
                </div>
            </div>

            {/* Auto-Generate Configuration Dialog */}
            <Dialog open={showAutoGenerate} onClose={() => setShowAutoGenerate(false)}>
                <DialogPanel className="max-w-md">
                    <div className="flex items-center gap-2 mb-4">
                        <Sparkles className="h-5 w-5 text-purple-600" />
                        <Title className="text-lg">Auto-Generate SGP</Title>
                    </div>

                    <Text className="text-gray-600 mb-6">
                        Configure AI parameters to generate personalized SGP suggestions based on available player props.
                    </Text>

                    <div className="space-y-4">
                        <div>
                            <Text className="mb-2 font-medium">Number of Parlays</Text>
                            <Select
                                value={autoGenConfig.numParlays.toString()}
                                onValueChange={(val) => setAutoGenConfig(prev => ({ ...prev, numParlays: parseInt(val) }))}
                            >
                                <SelectItem value="1">1 parlay</SelectItem>
                                <SelectItem value="2">2 parlays</SelectItem>
                                <SelectItem value="3">3 parlays</SelectItem>
                                <SelectItem value="5">5 parlays</SelectItem>
                            </Select>
                        </div>

                        <div>
                            <Text className="mb-2 font-medium">Legs per Parlay</Text>
                            <Select
                                value={autoGenConfig.numLegs.toString()}
                                onValueChange={(val) => setAutoGenConfig(prev => ({ ...prev, numLegs: parseInt(val) }))}
                            >
                                <SelectItem value="2">2 legs</SelectItem>
                                <SelectItem value="3">3 legs</SelectItem>
                                <SelectItem value="4">4 legs</SelectItem>
                                <SelectItem value="5">5 legs</SelectItem>
                                <SelectItem value="6">6 legs</SelectItem>
                            </Select>
                        </div>

                        <div>
                            <Text className="mb-2 font-medium">Risk Tolerance (applies to ALL parlays)</Text>
                            <Select
                                value={autoGenConfig.riskTolerance}
                                onValueChange={(val) => setAutoGenConfig(prev => ({
                                    ...prev,
                                    riskTolerance: val as 'conservative' | 'moderate' | 'aggressive'
                                }))}
                            >
                                <SelectItem value="conservative">
                                    🛡️ Conservative - Safe picks, players hitting averages
                                </SelectItem>
                                <SelectItem value="moderate">
                                    ⚖️ Moderate - Balanced, correlated picks
                                </SelectItem>
                                <SelectItem value="aggressive">
                                    🔥 Aggressive - High upside, boom-or-bust
                                </SelectItem>
                            </Select>
                        </div>

                        <div>
                            <Text className="mb-2 font-medium">Generation Mode</Text>
                            <Select
                                value={autoGenConfig.useConsensus ? "consensus" : "fast"}
                                onValueChange={(val) => setAutoGenConfig(prev => ({
                                    ...prev,
                                    useConsensus: val === "consensus"
                                }))}
                            >
                                <SelectItem value="fast">
                                    ⚡ Fast Mode - Single model (quick)
                                </SelectItem>
                                <SelectItem value="consensus">
                                    🐢 Consensus Mode - 5 models agree (slower, more confident)
                                </SelectItem>
                            </Select>
                            {autoGenConfig.useConsensus && (
                                <Text className="text-xs text-gray-500 mt-1">
                                    Consensus mode queries 5 different Groq models and returns only parlays that 3+ models agree on. Takes longer but produces more confident picks.
                                </Text>
                            )}
                        </div>
                    </div>

                    <div className="flex gap-3 mt-6">
                        <Button
                            variant="secondary"
                            onClick={() => setShowAutoGenerate(false)}
                            className="flex-1"
                        >
                            Cancel
                        </Button>
                        <Button
                            icon={Sparkles}
                            loading={autoGenerating}
                            disabled={autoGenerating}
                            onClick={() => autoGenerateSGP(false)}
                            className="flex-1 bg-purple-600 text-white hover:bg-purple-700"
                        >
                            {autoGenerating ? 'Generating...' : 'Generate'}
                        </Button>
                    </div>
                </DialogPanel>
            </Dialog>
        </div>
    );
}
