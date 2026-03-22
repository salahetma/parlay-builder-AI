'use client';

import { useEffect, useState } from 'react';
import {
    Card,
    Title,
    Text,
    Table,
    TableHead,
    TableHeaderCell,
    TableBody,
    TableRow,
    TableCell,
    Badge,
    Button,
    TabGroup,
    TabList,
    Tab,
    TabPanels,
    TabPanel,
} from '@tremor/react';
import { format } from 'date-fns';
import { formatInTimeZone } from 'date-fns-tz';
import { RefreshCw, TrendingUp } from 'lucide-react';
import Link from 'next/link';
import { gamesApi, oddsApi, Game, Odds } from '@/lib/api';

export default function GamesPage() {
    const [games, setGames] = useState<Game[]>([]);
    const [selectedGameOdds, setSelectedGameOdds] = useState<Record<string, Odds[]>>({});
    const [loading, setLoading] = useState(true);
    const [syncing, setSyncing] = useState<string | null>(null);
    const [activeTab, setActiveTab] = useState(0);

    const fetchGames = async (sport?: string) => {
        setLoading(true);
        try {
            const response = await gamesApi.getGames(sport);
            setGames(response.data);
        } catch (error) {
            console.error('Failed to fetch games:', error);
        } finally {
            setLoading(false);
        }
    };

    const syncGames = async (sport: string) => {
        setSyncing(sport);
        try {
            await gamesApi.syncGames(sport);
            await fetchGames();
        } catch (error) {
            console.error('Failed to sync games:', error);
        } finally {
            setSyncing(null);
        }
    };

    const fetchOdds = async (gameId: string) => {
        if (selectedGameOdds[gameId]) return;
        try {
            const response = await oddsApi.getGameOdds(gameId);
            setSelectedGameOdds((prev) => ({ ...prev, [gameId]: response.data }));
        } catch (error) {
            console.error('Failed to fetch odds:', error);
        }
    };

    useEffect(() => {
        fetchGames();
    }, []);

    const nbaGames = games.filter((g) => g.sport_key.includes('basketball'));
    const nflGames = games.filter((g) => g.sport_key.includes('football'));

    const formatOdds = (price?: number) => {
        if (!price) return '-';
        return price > 0 ? `+${price}` : price.toString();
    };

    const GamesList = ({ games, sport }: { games: Game[]; sport: string }) => (
        <div>
            <div className="flex gap-2 mb-4">
                <Button
                    size="xs"
                    variant="secondary"
                    icon={RefreshCw}
                    loading={syncing === sport}
                    onClick={() => syncGames(sport)}
                >
                    Sync {sport.toUpperCase()}
                </Button>
            </div>

            {games.length === 0 ? (
                <div className="text-center py-8 text-gray-500">
                    <p>No {sport.toUpperCase()} games found. Click sync to fetch latest games.</p>
                </div>
            ) : (
                <div className="space-y-4">
                    {games.map((game) => (
                        <Card key={game.id} className="hover:shadow-lg transition-shadow">
                            <div className="flex justify-between items-start">
                                <div>
                                    <div className="flex items-center gap-3 mb-2">
                                        <Badge color={game.sport_key.includes('basketball') ? 'orange' : 'green'}>
                                            {game.sport_key.includes('nba') ? 'NBA' : 'NFL'}
                                        </Badge>
                                        <Text className="text-gray-500">
                                            {format(new Date(game.commence_time), 'EEEE, MMM d @ h:mm a')} {Intl.DateTimeFormat().resolvedOptions().timeZone}
                                        </Text>
                                    </div>
                                    <Title className="text-lg">
                                        {game.away_team} @ {game.home_team}
                                    </Title>
                                </div>
                                <div className="flex gap-2">
                                    <Button
                                        size="xs"
                                        variant="light"
                                        onClick={() => fetchOdds(game.id)}
                                    >
                                        View Odds
                                    </Button>
                                    <Link href={`/sgp?game=${game.id}`}>
                                        <Button size="xs" icon={TrendingUp}>
                                            Build SGP
                                        </Button>
                                    </Link>
                                </div>
                            </div>

                            {selectedGameOdds[game.id] && (
                                <div className="mt-4 border-t pt-4">
                                    <Text className="font-medium mb-2">Moneyline Odds</Text>
                                    <Table>
                                        <TableHead>
                                            <TableRow>
                                                <TableHeaderCell>Sportsbook</TableHeaderCell>
                                                <TableHeaderCell>{game.away_team}</TableHeaderCell>
                                                <TableHeaderCell>{game.home_team}</TableHeaderCell>
                                            </TableRow>
                                        </TableHead>
                                        <TableBody>
                                            {selectedGameOdds[game.id]
                                                .filter((o) => o.market === 'h2h')
                                                .map((odds) => (
                                                    <TableRow key={odds.id}>
                                                        <TableCell>{odds.bookmaker}</TableCell>
                                                        <TableCell className={odds.away_price && odds.away_price > 0 ? 'text-green-600' : ''}>
                                                            {formatOdds(odds.away_price)}
                                                        </TableCell>
                                                        <TableCell className={odds.home_price && odds.home_price > 0 ? 'text-green-600' : ''}>
                                                            {formatOdds(odds.home_price)}
                                                        </TableCell>
                                                    </TableRow>
                                                ))}
                                        </TableBody>
                                    </Table>
                                </div>
                            )}
                        </Card>
                    ))}
                </div>
            )}
        </div>
    );

    return (
        <div className="space-y-6">
            <div>
                <Title>Games</Title>
                <Text>Browse upcoming NBA and NFL games with odds from multiple sportsbooks</Text>
            </div>

            <TabGroup index={activeTab} onIndexChange={setActiveTab}>
                <TabList>
                    <Tab>All Games ({games.length})</Tab>
                    <Tab>NBA ({nbaGames.length})</Tab>
                    <Tab>NFL ({nflGames.length})</Tab>
                </TabList>
                <TabPanels>
                    <TabPanel>
                        <GamesList games={games} sport="all" />
                    </TabPanel>
                    <TabPanel>
                        <GamesList games={nbaGames} sport="nba" />
                    </TabPanel>
                    <TabPanel>
                        <GamesList games={nflGames} sport="nfl" />
                    </TabPanel>
                </TabPanels>
            </TabGroup>
        </div>
    );
}
