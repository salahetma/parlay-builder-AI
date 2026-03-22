'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
    Table,
    TableHead,
    TableHeaderCell,
    TableBody,
    TableRow,
    TableCell,
    Badge,
    Button,
} from '@tremor/react';
import { format } from 'date-fns';
import { RefreshCw, Sparkles, Wrench } from 'lucide-react';
import { gamesApi, analysisApi, Game, SGPSuggestion } from '@/lib/api';
import { logger } from '@/lib/logger';

export default function GamesTable() {
    const router = useRouter();
    const [games, setGames] = useState<Game[]>([]);
    const [loading, setLoading] = useState(true);
    const [syncing, setSyncing] = useState(false);
    const [generatingFor, setGeneratingFor] = useState<string | null>(null);

    const fetchGames = async () => {
        setLoading(true);
        try {
            const response = await gamesApi.getGames();
            setGames(response.data);
        } catch (error) {
            console.error('Failed to fetch games:', error);
        } finally {
            setLoading(false);
        }
    };

    const syncGames = async (sport: string) => {
        setSyncing(true);
        try {
            await gamesApi.syncGames(sport);
            await fetchGames();
        } catch (error) {
            console.error('Failed to sync games:', error);
        } finally {
            setSyncing(false);
        }
    };

    useEffect(() => {
        fetchGames();
    }, []);

    const getSportBadgeColor = (sportKey: string) => {
        if (sportKey.includes('basketball')) return 'orange';
        if (sportKey.includes('football')) return 'green';
        return 'gray';
    };

    const getSportLabel = (sportKey: string) => {
        if (sportKey.includes('nba')) return 'NBA';
        if (sportKey.includes('nfl')) return 'NFL';
        return sportKey;
    };

    const handleQuickSGP = async (game: Game) => {
        logger.info('⚡ Quick SGP from dashboard', {
            game: `${game.away_team} @ ${game.home_team}`,
        });

        setGeneratingFor(game.id);
        try {
            const response = await analysisApi.generateSGP({
                game_id: game.id,
                target_odds: 400,
                num_legs: 3,
                risk_tolerance: 'moderate',
                auto_sync_props: true,
            });

            // Store suggestions in sessionStorage and navigate
            if (response.data.suggestions.length > 0) {
                sessionStorage.setItem('sgpSuggestions', JSON.stringify(response.data.suggestions));
                logger.success('✅ Quick SGP generated, navigating to builder');
                router.push(`/sgp?game=${game.id}&autoSuggestions=true`);
            } else {
                logger.warn('⚠️ No suggestions generated');
                alert('No SGP suggestions could be generated. Try the manual builder.');
                router.push(`/sgp?game=${game.id}`);
            }
        } catch (error) {
            logger.error('❌ Quick SGP failed', error);
            alert('Failed to generate SGP. Please try again.');
        } finally {
            setGeneratingFor(null);
        }
    };

    if (loading) {
        return (
            <div className="animate-pulse space-y-2">
                {[1, 2, 3].map((i) => (
                    <div key={i} className="h-12 bg-gray-200 rounded"></div>
                ))}
            </div>
        );
    }

    return (
        <div>
            <div className="flex gap-2 mb-4">
                <Button
                    size="xs"
                    variant="secondary"
                    icon={RefreshCw}
                    loading={syncing}
                    onClick={() => syncGames('nba')}
                >
                    Sync NBA
                </Button>
                <Button
                    size="xs"
                    variant="secondary"
                    icon={RefreshCw}
                    loading={syncing}
                    onClick={() => syncGames('nfl')}
                >
                    Sync NFL
                </Button>
            </div>

            {games.length === 0 ? (
                <div className="text-center py-8 text-gray-500">
                    <p>No games found. Click sync to fetch from The-Odds-API.</p>
                    <p className="text-sm mt-2">Free tier: 500 requests/month</p>
                </div>
            ) : (
                <Table>
                    <TableHead>
                        <TableRow>
                            <TableHeaderCell>Sport</TableHeaderCell>
                            <TableHeaderCell>Matchup</TableHeaderCell>
                            <TableHeaderCell>Date/Time</TableHeaderCell>
                            <TableHeaderCell>Status</TableHeaderCell>
                            <TableHeaderCell>Actions</TableHeaderCell>
                        </TableRow>
                    </TableHead>
                    <TableBody>
                        {games.map((game) => (
                            <TableRow key={game.id}>
                                <TableCell>
                                    <Badge color={getSportBadgeColor(game.sport_key)}>
                                        {getSportLabel(game.sport_key)}
                                    </Badge>
                                </TableCell>
                                <TableCell>
                                    <span className="font-medium">{game.away_team}</span>
                                    <span className="text-gray-500 mx-2">@</span>
                                    <span className="font-medium">{game.home_team}</span>
                                </TableCell>
                                <TableCell>
                                    {format(new Date(game.commence_time), 'MMM d, h:mm a')}
                                    <span className="text-xs text-gray-400 ml-1">
                                        {Intl.DateTimeFormat().resolvedOptions().timeZone.split('/').pop()}
                                    </span>
                                </TableCell>
                                <TableCell>
                                    <Badge color={game.completed ? 'gray' : 'green'}>
                                        {game.completed ? 'Completed' : 'Upcoming'}
                                    </Badge>
                                </TableCell>
                                <TableCell>
                                    <div className="flex gap-2">
                                        <Button
                                            size="xs"
                                            icon={Sparkles}
                                            color="purple"
                                            loading={generatingFor === game.id}
                                            onClick={() => handleQuickSGP(game)}
                                        >
                                            Quick SGP
                                        </Button>
                                        <Button
                                            size="xs"
                                            variant="light"
                                            icon={Wrench}
                                            onClick={() => router.push(`/sgp?game=${game.id}`)}
                                        >
                                            Builder
                                        </Button>
                                    </div>
                                </TableCell>
                            </TableRow>
                        ))}
                    </TableBody>
                </Table>
            )}
        </div>
    );
}
