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
    Grid,
    Metric,
    Flex,
    ProgressBar,
    Select,
    SelectItem,
} from '@tremor/react';
import { TrendingUp, TrendingDown, Activity, Users, Target, Zap } from 'lucide-react';
import { gamesApi, Game } from '@/lib/api';

interface TeamStats {
    team_id?: number;
    games_played: number;
    wins: number;
    losses: number;
    win_pct: number;
    points_per_game: number;
    rebounds_per_game: number;
    assists_per_game: number;
    field_goal_pct: number;
    three_point_pct: number;
    free_throw_pct: number;
    offensive_rebounds: number;
    defensive_rebounds: number;
    steals: number;
    blocks: number;
    turnovers: number;
    plus_minus: number;
    offensive_rating: number;
    defensive_rating: number;
    net_rating: number;
    pace: number;
}

interface TeamForm {
    team_name: string;
    last_n_games: number;
    wins: number;
    losses: number;
    avg_points_scored: number;
    avg_points_allowed: number;
    avg_margin: number;
    home_record: number;
    streak: string;
}

interface MatchupFactors {
    expected_pace: number;
    pace_description: string;
    home_expected_efficiency: number;
    away_expected_efficiency: number;
    home_expected_points: number;
    away_expected_points: number;
    expected_total: number;
    home_advantage: string;
    home_net_rating: number;
    away_net_rating: number;
    home_def_rating: number;
    away_def_rating: number;
    home_reb_per_game: number;
    away_reb_per_game: number;
    home_3pt_pct: number;
    away_3pt_pct: number;
}

interface PlayerGameDetail {
    opponent: string;
    home: boolean;
    pts: number;
    reb: number;
    ast: number;
    min: number;
    fg3m: number;
}

interface PlayerContext {
    player_name: string;
    player_id: number;
    prop_type: string;
    line: number;
    recent_values: number[];
    average: number;
    hit_rate: number;
    hits_last_10: number;
    season_averages: {
        points: number;
        rebounds: number;
        assists: number;
        steals: number;
        blocks: number;
        turnovers: number;
        minutes: number;
        three_pointers: number;
        games_played: number;
    };
    games_analyzed: number;
    home_average: number;
    away_average: number;
    home_away_diff: number;
    minutes_avg_last_5: number;
    minutes_trend: number;
    last_5_games: PlayerGameDetail[];
}

interface GameContext {
    home_team: {
        name: string;
        season_stats: TeamStats;
        recent_form: TeamForm;
    };
    away_team: {
        name: string;
        season_stats: TeamStats;
        recent_form: TeamForm;
    };
    matchup_factors: MatchupFactors;
}

export default function GameInsightsPage() {
    const [games, setGames] = useState<Game[]>([]);
    const [selectedGame, setSelectedGame] = useState<Game | null>(null);
    const [gameContext, setGameContext] = useState<GameContext | null>(null);
    const [playerContexts, setPlayerContexts] = useState<PlayerContext[]>([]);
    const [loading, setLoading] = useState(false);

    useEffect(() => {
        fetchGames();
    }, []);

    const fetchGames = async () => {
        try {
            // Fetch all upcoming games (NBA and NFL)
            const response = await gamesApi.getGames();
            setGames(response.data);
            if (response.data.length > 0) {
                setSelectedGame(response.data[0]);
            }
        } catch (error) {
            console.error('Failed to fetch games:', error);
        }
    };

    const fetchGameInsights = async (gameId: string) => {
        setLoading(true);
        try {
            // Call backend endpoint to get game context
            const response = await fetch(`http://localhost:8000/analysis/game-context/${gameId}`);
            const data = await response.json();
            setGameContext(data.game_context);
            setPlayerContexts(data.player_contexts || []);
        } catch (error) {
            console.error('Failed to fetch game insights:', error);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        if (selectedGame) {
            fetchGameInsights(selectedGame.id);
        }
    }, [selectedGame]);

    const formatPercentage = (value: number) => `${(value * 100).toFixed(1)}%`;
    const formatStat = (value: number) => value.toFixed(1);

    return (
        <div className="p-6 space-y-6">
            <div className="flex items-center justify-between">
                <div>
                    <Title>Game Insights & Analytics</Title>
                    <Text>Comprehensive team and player statistics for betting analysis</Text>
                </div>
            </div>

            {/* Game Selector */}
            <Card>
                <Text className="mb-2">Select Game</Text>
                <Select
                    value={selectedGame?.id}
                    onValueChange={(value) => {
                        const game = games.find((g) => g.id === value);
                        if (game) setSelectedGame(game);
                    }}
                >
                    {games.map((game) => (
                        <SelectItem key={game.id} value={game.id}>
                            {game.away_team} @ {game.home_team} - {new Date(game.commence_time).toLocaleDateString()}
                        </SelectItem>
                    ))}
                </Select>
            </Card>

            {loading && (
                <Card>
                    <Text>Loading insights...</Text>
                </Card>
            )}

            {!loading && selectedGame && gameContext && (
                <>
                    {/* Matchup Overview */}
                    <Card>
                        <Title>Matchup Overview: {selectedGame.away_team} @ {selectedGame.home_team}</Title>
                        <Grid numItemsMd={2} numItemsLg={4} className="gap-6 mt-6">
                            <Card decoration="top" decorationColor="blue">
                                <Flex alignItems="start">
                                    <div>
                                        <Text>Expected Pace</Text>
                                        <Metric>{formatStat(gameContext.matchup_factors.expected_pace)}</Metric>
                                        <Text className="mt-1">
                                            <Badge color={
                                                gameContext.matchup_factors.pace_description === 'Fast' ? 'green' :
                                                    gameContext.matchup_factors.pace_description === 'Slow' ? 'red' : 'yellow'
                                            }>
                                                {gameContext.matchup_factors.pace_description}
                                            </Badge>
                                        </Text>
                                    </div>
                                    <Activity className="h-8 w-8 text-blue-500" />
                                </Flex>
                            </Card>

                            <Card decoration="top" decorationColor="green">
                                <Flex alignItems="start">
                                    <div>
                                        <Text>Expected Total</Text>
                                        <Metric>{formatStat(gameContext.matchup_factors.expected_total)}</Metric>
                                        <Text className="mt-1 text-gray-500">Combined score projection</Text>
                                    </div>
                                    <Target className="h-8 w-8 text-green-500" />
                                </Flex>
                            </Card>

                            <Card decoration="top" decorationColor="purple">
                                <Flex alignItems="start">
                                    <div>
                                        <Text>Home Expected</Text>
                                        <Metric>{formatStat(gameContext.matchup_factors.home_expected_points)}</Metric>
                                        <Text className="mt-1 text-gray-500">{selectedGame.home_team}</Text>
                                    </div>
                                    <TrendingUp className="h-8 w-8 text-purple-500" />
                                </Flex>
                            </Card>

                            <Card decoration="top" decorationColor="orange">
                                <Flex alignItems="start">
                                    <div>
                                        <Text>Away Expected</Text>
                                        <Metric>{formatStat(gameContext.matchup_factors.away_expected_points)}</Metric>
                                        <Text className="mt-1 text-gray-500">{selectedGame.away_team}</Text>
                                    </div>
                                    <TrendingDown className="h-8 w-8 text-orange-500" />
                                </Flex>
                            </Card>
                        </Grid>
                    </Card>

                    {/* Team Stats Comparison */}
                    <Grid numItemsLg={2} className="gap-6">
                        {/* Home Team */}
                        <Card>
                            <Title>{selectedGame.home_team} (Home)</Title>
                            <div className="mt-4 space-y-4">
                                <div>
                                    <Flex>
                                        <Text>Record</Text>
                                        <Text className="font-semibold">
                                            {gameContext.home_team.season_stats.wins}-{gameContext.home_team.season_stats.losses}
                                            {' '}({formatPercentage(gameContext.home_team.season_stats.win_pct)})
                                        </Text>
                                    </Flex>
                                </div>

                                <div>
                                    <Flex>
                                        <Text>Points Per Game</Text>
                                        <Text className="font-semibold">{formatStat(gameContext.home_team.season_stats.points_per_game)}</Text>
                                    </Flex>
                                    <ProgressBar value={(gameContext.home_team.season_stats.points_per_game / 130) * 100} color="blue" className="mt-2" />
                                </div>

                                <div>
                                    <Flex>
                                        <Text>Offensive Rating</Text>
                                        <Text className="font-semibold">{formatStat(gameContext.home_team.season_stats.offensive_rating)}</Text>
                                    </Flex>
                                    <ProgressBar value={(gameContext.home_team.season_stats.offensive_rating / 120) * 100} color="green" className="mt-2" />
                                </div>

                                <div>
                                    <Flex>
                                        <Text>Defensive Rating</Text>
                                        <Text className="font-semibold">{formatStat(gameContext.home_team.season_stats.defensive_rating)}</Text>
                                    </Flex>
                                    <ProgressBar value={(130 - gameContext.home_team.season_stats.defensive_rating) / 130 * 100} color="red" className="mt-2" />
                                    <Text className="text-xs text-gray-500 mt-1">Lower is better</Text>
                                </div>

                                <div>
                                    <Flex>
                                        <Text>Pace</Text>
                                        <Text className="font-semibold">{formatStat(gameContext.home_team.season_stats.pace)}</Text>
                                    </Flex>
                                    <ProgressBar value={(gameContext.home_team.season_stats.pace / 110) * 100} color="purple" className="mt-2" />
                                </div>

                                <div>
                                    <Flex>
                                        <Text>Net Rating</Text>
                                        <Text className={`font-semibold ${gameContext.home_team.season_stats.net_rating > 0 ? 'text-green-600' : 'text-red-600'}`}>
                                            {gameContext.home_team.season_stats.net_rating > 0 ? '+' : ''}{formatStat(gameContext.home_team.season_stats.net_rating)}
                                        </Text>
                                    </Flex>
                                </div>

                                <div className="pt-4 border-t">
                                    <Text className="font-semibold mb-2">Recent Form (L10)</Text>
                                    <Flex>
                                        <Text>Record</Text>
                                        <Text>{gameContext.home_team.recent_form.wins}-{gameContext.home_team.recent_form.losses}</Text>
                                    </Flex>
                                    <Flex className="mt-1">
                                        <Text>Streak</Text>
                                        <Badge color={gameContext.home_team.recent_form.streak.startsWith('W') ? 'green' : 'red'}>
                                            {gameContext.home_team.recent_form.streak}
                                        </Badge>
                                    </Flex>
                                    <Flex className="mt-1">
                                        <Text>Avg Margin</Text>
                                        <Text className={gameContext.home_team.recent_form.avg_margin > 0 ? 'text-green-600' : 'text-red-600'}>
                                            {gameContext.home_team.recent_form.avg_margin > 0 ? '+' : ''}{formatStat(gameContext.home_team.recent_form.avg_margin)}
                                        </Text>
                                    </Flex>
                                </div>

                                <div className="pt-4 border-t">
                                    <Text className="font-semibold mb-2">Shooting</Text>
                                    <Flex>
                                        <Text>FG%</Text>
                                        <Text>{formatPercentage(gameContext.home_team.season_stats.field_goal_pct)}</Text>
                                    </Flex>
                                    <Flex className="mt-1">
                                        <Text>3PT%</Text>
                                        <Text>{formatPercentage(gameContext.home_team.season_stats.three_point_pct)}</Text>
                                    </Flex>
                                    <Flex className="mt-1">
                                        <Text>FT%</Text>
                                        <Text>{formatPercentage(gameContext.home_team.season_stats.free_throw_pct)}</Text>
                                    </Flex>
                                </div>

                                <div className="pt-4 border-t">
                                    <Text className="font-semibold mb-2">Other Stats</Text>
                                    <Flex>
                                        <Text>Rebounds/Game</Text>
                                        <Text>{formatStat(gameContext.home_team.season_stats.rebounds_per_game)}</Text>
                                    </Flex>
                                    <Flex className="mt-1">
                                        <Text>Assists/Game</Text>
                                        <Text>{formatStat(gameContext.home_team.season_stats.assists_per_game)}</Text>
                                    </Flex>
                                    <Flex className="mt-1">
                                        <Text>Steals/Game</Text>
                                        <Text>{formatStat(gameContext.home_team.season_stats.steals)}</Text>
                                    </Flex>
                                    <Flex className="mt-1">
                                        <Text>Blocks/Game</Text>
                                        <Text>{formatStat(gameContext.home_team.season_stats.blocks)}</Text>
                                    </Flex>
                                    <Flex className="mt-1">
                                        <Text>Turnovers/Game</Text>
                                        <Text>{formatStat(gameContext.home_team.season_stats.turnovers)}</Text>
                                    </Flex>
                                </div>
                            </div>
                        </Card>

                        {/* Away Team */}
                        <Card>
                            <Title>{selectedGame.away_team} (Away)</Title>
                            <div className="mt-4 space-y-4">
                                <div>
                                    <Flex>
                                        <Text>Record</Text>
                                        <Text className="font-semibold">
                                            {gameContext.away_team.season_stats.wins}-{gameContext.away_team.season_stats.losses}
                                            {' '}({formatPercentage(gameContext.away_team.season_stats.win_pct)})
                                        </Text>
                                    </Flex>
                                </div>

                                <div>
                                    <Flex>
                                        <Text>Points Per Game</Text>
                                        <Text className="font-semibold">{formatStat(gameContext.away_team.season_stats.points_per_game)}</Text>
                                    </Flex>
                                    <ProgressBar value={(gameContext.away_team.season_stats.points_per_game / 130) * 100} color="blue" className="mt-2" />
                                </div>

                                <div>
                                    <Flex>
                                        <Text>Offensive Rating</Text>
                                        <Text className="font-semibold">{formatStat(gameContext.away_team.season_stats.offensive_rating)}</Text>
                                    </Flex>
                                    <ProgressBar value={(gameContext.away_team.season_stats.offensive_rating / 120) * 100} color="green" className="mt-2" />
                                </div>

                                <div>
                                    <Flex>
                                        <Text>Defensive Rating</Text>
                                        <Text className="font-semibold">{formatStat(gameContext.away_team.season_stats.defensive_rating)}</Text>
                                    </Flex>
                                    <ProgressBar value={(130 - gameContext.away_team.season_stats.defensive_rating) / 130 * 100} color="red" className="mt-2" />
                                    <Text className="text-xs text-gray-500 mt-1">Lower is better</Text>
                                </div>

                                <div>
                                    <Flex>
                                        <Text>Pace</Text>
                                        <Text className="font-semibold">{formatStat(gameContext.away_team.season_stats.pace)}</Text>
                                    </Flex>
                                    <ProgressBar value={(gameContext.away_team.season_stats.pace / 110) * 100} color="purple" className="mt-2" />
                                </div>

                                <div>
                                    <Flex>
                                        <Text>Net Rating</Text>
                                        <Text className={`font-semibold ${gameContext.away_team.season_stats.net_rating > 0 ? 'text-green-600' : 'text-red-600'}`}>
                                            {gameContext.away_team.season_stats.net_rating > 0 ? '+' : ''}{formatStat(gameContext.away_team.season_stats.net_rating)}
                                        </Text>
                                    </Flex>
                                </div>

                                <div className="pt-4 border-t">
                                    <Text className="font-semibold mb-2">Recent Form (L10)</Text>
                                    <Flex>
                                        <Text>Record</Text>
                                        <Text>{gameContext.away_team.recent_form.wins}-{gameContext.away_team.recent_form.losses}</Text>
                                    </Flex>
                                    <Flex className="mt-1">
                                        <Text>Streak</Text>
                                        <Badge color={gameContext.away_team.recent_form.streak.startsWith('W') ? 'green' : 'red'}>
                                            {gameContext.away_team.recent_form.streak}
                                        </Badge>
                                    </Flex>
                                    <Flex className="mt-1">
                                        <Text>Avg Margin</Text>
                                        <Text className={gameContext.away_team.recent_form.avg_margin > 0 ? 'text-green-600' : 'text-red-600'}>
                                            {gameContext.away_team.recent_form.avg_margin > 0 ? '+' : ''}{formatStat(gameContext.away_team.recent_form.avg_margin)}
                                        </Text>
                                    </Flex>
                                </div>

                                <div className="pt-4 border-t">
                                    <Text className="font-semibold mb-2">Shooting</Text>
                                    <Flex>
                                        <Text>FG%</Text>
                                        <Text>{formatPercentage(gameContext.away_team.season_stats.field_goal_pct)}</Text>
                                    </Flex>
                                    <Flex className="mt-1">
                                        <Text>3PT%</Text>
                                        <Text>{formatPercentage(gameContext.away_team.season_stats.three_point_pct)}</Text>
                                    </Flex>
                                    <Flex className="mt-1">
                                        <Text>FT%</Text>
                                        <Text>{formatPercentage(gameContext.away_team.season_stats.free_throw_pct)}</Text>
                                    </Flex>
                                </div>

                                <div className="pt-4 border-t">
                                    <Text className="font-semibold mb-2">Other Stats</Text>
                                    <Flex>
                                        <Text>Rebounds/Game</Text>
                                        <Text>{formatStat(gameContext.away_team.season_stats.rebounds_per_game)}</Text>
                                    </Flex>
                                    <Flex className="mt-1">
                                        <Text>Assists/Game</Text>
                                        <Text>{formatStat(gameContext.away_team.season_stats.assists_per_game)}</Text>
                                    </Flex>
                                    <Flex className="mt-1">
                                        <Text>Steals/Game</Text>
                                        <Text>{formatStat(gameContext.away_team.season_stats.steals)}</Text>
                                    </Flex>
                                    <Flex className="mt-1">
                                        <Text>Blocks/Game</Text>
                                        <Text>{formatStat(gameContext.away_team.season_stats.blocks)}</Text>
                                    </Flex>
                                    <Flex className="mt-1">
                                        <Text>Turnovers/Game</Text>
                                        <Text>{formatStat(gameContext.away_team.season_stats.turnovers)}</Text>
                                    </Flex>
                                </div>
                            </div>
                        </Card>
                    </Grid>

                    {/* Player Insights */}
                    {playerContexts.length > 0 && (
                        <Card>
                            <Title>Player Performance Insights</Title>
                            <Text className="mb-4">Detailed statistics for key players in this matchup</Text>
                            <div className="space-y-6">
                                {playerContexts.map((player, idx) => (
                                    <div key={idx} className="border-b pb-6 last:border-b-0">
                                        <div className="flex items-center justify-between mb-4">
                                            <div>
                                                <Text className="text-lg font-semibold">{player.player_name}</Text>
                                                <Text className="text-gray-500">Last {player.games_analyzed} games analyzed</Text>
                                            </div>
                                            <Users className="h-8 w-8 text-blue-500" />
                                        </div>

                                        <Grid numItemsMd={2} numItemsLg={4} className="gap-4 mb-4">
                                            <div>
                                                <Text>Season PPG</Text>
                                                <Metric>{formatStat(player.season_averages.points)}</Metric>
                                            </div>
                                            <div>
                                                <Text>Season RPG</Text>
                                                <Metric>{formatStat(player.season_averages.rebounds)}</Metric>
                                            </div>
                                            <div>
                                                <Text>Season APG</Text>
                                                <Metric>{formatStat(player.season_averages.assists)}</Metric>
                                            </div>
                                            <div>
                                                <Text>Minutes/Game</Text>
                                                <Metric>{formatStat(player.minutes_avg_last_5)}</Metric>
                                                {player.minutes_trend !== 0 && (
                                                    <Flex className="mt-1">
                                                        {player.minutes_trend > 0 ? (
                                                            <TrendingUp className="h-4 w-4 text-green-500" />
                                                        ) : (
                                                            <TrendingDown className="h-4 w-4 text-red-500" />
                                                        )}
                                                        <Text className={player.minutes_trend > 0 ? 'text-green-600' : 'text-red-600'}>
                                                            {player.minutes_trend > 0 ? '+' : ''}{formatStat(player.minutes_trend)} trend
                                                        </Text>
                                                    </Flex>
                                                )}
                                            </div>
                                        </Grid>

                                        {(player.home_average > 0 || player.away_average > 0) && (
                                            <div className="mb-4">
                                                <Text className="font-semibold mb-2">Home/Away Splits</Text>
                                                <Grid numItemsMd={3} className="gap-4">
                                                    <div>
                                                        <Text>Home Average</Text>
                                                        <Text className="font-semibold text-lg">{formatStat(player.home_average)}</Text>
                                                    </div>
                                                    <div>
                                                        <Text>Away Average</Text>
                                                        <Text className="font-semibold text-lg">{formatStat(player.away_average)}</Text>
                                                    </div>
                                                    <div>
                                                        <Text>Difference</Text>
                                                        <Text className={`font-semibold text-lg ${player.home_away_diff > 0 ? 'text-green-600' : 'text-red-600'}`}>
                                                            {player.home_away_diff > 0 ? '+' : ''}{formatStat(player.home_away_diff)}
                                                        </Text>
                                                    </div>
                                                </Grid>
                                            </div>
                                        )}

                                        {player.last_5_games && player.last_5_games.length > 0 && (
                                            <div>
                                                <Text className="font-semibold mb-2">Last 5 Games</Text>
                                                <Table>
                                                    <TableHead>
                                                        <TableRow>
                                                            <TableHeaderCell>Opponent</TableHeaderCell>
                                                            <TableHeaderCell>Location</TableHeaderCell>
                                                            <TableHeaderCell>PTS</TableHeaderCell>
                                                            <TableHeaderCell>REB</TableHeaderCell>
                                                            <TableHeaderCell>AST</TableHeaderCell>
                                                            <TableHeaderCell>3PM</TableHeaderCell>
                                                            <TableHeaderCell>MIN</TableHeaderCell>
                                                        </TableRow>
                                                    </TableHead>
                                                    <TableBody>
                                                        {player.last_5_games.map((game, gameIdx) => (
                                                            <TableRow key={gameIdx}>
                                                                <TableCell>{game.opponent}</TableCell>
                                                                <TableCell>
                                                                    <Badge color={game.home ? 'blue' : 'gray'}>
                                                                        {game.home ? 'Home' : 'Away'}
                                                                    </Badge>
                                                                </TableCell>
                                                                <TableCell>{game.pts}</TableCell>
                                                                <TableCell>{game.reb}</TableCell>
                                                                <TableCell>{game.ast}</TableCell>
                                                                <TableCell>{game.fg3m}</TableCell>
                                                                <TableCell>{formatStat(game.min)}</TableCell>
                                                            </TableRow>
                                                        ))}
                                                    </TableBody>
                                                </Table>
                                            </div>
                                        )}
                                    </div>
                                ))}
                            </div>
                        </Card>
                    )}
                </>
            )}
        </div>
    );
}
