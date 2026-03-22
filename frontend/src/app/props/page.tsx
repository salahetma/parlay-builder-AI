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
    TextInput,
    Select,
    SelectItem,
} from '@tremor/react';
import { Search, Brain, Plus } from 'lucide-react';
import { propsApi, analysisApi, PlayerProp, AnalysisResponse } from '@/lib/api';

export default function PropsPage() {
    const [props, setProps] = useState<PlayerProp[]>([]);
    const [filteredProps, setFilteredProps] = useState<PlayerProp[]>([]);
    const [loading, setLoading] = useState(true);
    const [searchTerm, setSearchTerm] = useState('');
    const [marketFilter, setMarketFilter] = useState('all');
    const [analyzing, setAnalyzing] = useState<number | null>(null);
    const [analyses, setAnalyses] = useState<Record<number, AnalysisResponse>>({});

    useEffect(() => {
        const fetchProps = async () => {
            try {
                // Fetch props for available games
                const response = await propsApi.getGameProps('all');
                setProps(response.data);
                setFilteredProps(response.data);
            } catch (error) {
                console.error('Failed to fetch props:', error);
            } finally {
                setLoading(false);
            }
        };

        fetchProps();
    }, []);

    useEffect(() => {
        let filtered = props;

        if (searchTerm) {
            filtered = filtered.filter((p) =>
                p.player_name.toLowerCase().includes(searchTerm.toLowerCase())
            );
        }

        if (marketFilter !== 'all') {
            filtered = filtered.filter((p) => p.market === marketFilter);
        }

        setFilteredProps(filtered);
    }, [searchTerm, marketFilter, props]);

    const analyzeProp = async (prop: PlayerProp) => {
        setAnalyzing(prop.id);
        try {
            const response = await analysisApi.analyzeProp({
                player_name: prop.player_name,
                team: 'Unknown', // Would need game context
                opponent: 'Unknown',
                prop_type: prop.market,
                line: prop.line,
                over_under: 'over',
                odds: prop.over_price,
            });
            setAnalyses((prev) => ({ ...prev, [prop.id]: response.data }));
        } catch (error) {
            console.error('Failed to analyze prop:', error);
        } finally {
            setAnalyzing(null);
        }
    };

    const formatOdds = (price: number) => {
        return price > 0 ? `+${price}` : price.toString();
    };

    const getMarketLabel = (market: string) => {
        const labels: Record<string, string> = {
            player_points: 'Points',
            player_rebounds: 'Rebounds',
            player_assists: 'Assists',
            player_threes: '3-Pointers',
            player_blocks: 'Blocks',
            player_steals: 'Steals',
            player_pass_yds: 'Pass Yards',
            player_rush_yds: 'Rush Yards',
            player_reception_yds: 'Rec Yards',
            player_tds: 'Touchdowns',
        };
        return labels[market] || market;
    };

    const uniqueMarkets = Array.from(new Set(props.map((p) => p.market)));

    if (loading) {
        return (
            <div className="space-y-6">
                <div>
                    <Title>Player Props</Title>
                    <Text>Loading props...</Text>
                </div>
                <div className="animate-pulse space-y-4">
                    {[1, 2, 3].map((i) => (
                        <div key={i} className="h-20 bg-gray-200 rounded"></div>
                    ))}
                </div>
            </div>
        );
    }

    return (
        <div className="space-y-6">
            <div>
                <Title>Player Props</Title>
                <Text>Analyze player props with AI to find value bets</Text>
            </div>

            {/* Filters */}
            <Card>
                <div className="flex gap-4">
                    <div className="flex-1">
                        <TextInput
                            icon={Search}
                            placeholder="Search players..."
                            value={searchTerm}
                            onChange={(e) => setSearchTerm(e.target.value)}
                        />
                    </div>
                    <Select
                        value={marketFilter}
                        onValueChange={setMarketFilter}
                        className="w-48"
                    >
                        <SelectItem value="all">All Markets</SelectItem>
                        {uniqueMarkets.map((market) => (
                            <SelectItem key={market} value={market}>
                                {getMarketLabel(market)}
                            </SelectItem>
                        ))}
                    </Select>
                </div>
            </Card>

            {/* Props Table */}
            {filteredProps.length === 0 ? (
                <Card>
                    <div className="text-center py-8 text-gray-500">
                        <p>No player props found. Sync games first to fetch available props.</p>
                    </div>
                </Card>
            ) : (
                <Card>
                    <Table>
                        <TableHead>
                            <TableRow>
                                <TableHeaderCell>Player</TableHeaderCell>
                                <TableHeaderCell>Market</TableHeaderCell>
                                <TableHeaderCell>Line</TableHeaderCell>
                                <TableHeaderCell>Over</TableHeaderCell>
                                <TableHeaderCell>Under</TableHeaderCell>
                                <TableHeaderCell>Sportsbook</TableHeaderCell>
                                <TableHeaderCell>Actions</TableHeaderCell>
                            </TableRow>
                        </TableHead>
                        <TableBody>
                            {filteredProps.map((prop) => (
                                <>
                                    <TableRow key={prop.id}>
                                        <TableCell className="font-medium">{prop.player_name}</TableCell>
                                        <TableCell>
                                            <Badge color="blue">{getMarketLabel(prop.market)}</Badge>
                                        </TableCell>
                                        <TableCell className="font-bold">{prop.line}</TableCell>
                                        <TableCell className={prop.over_price > 0 ? 'text-green-600' : ''}>
                                            {formatOdds(prop.over_price)}
                                        </TableCell>
                                        <TableCell className={prop.under_price > 0 ? 'text-green-600' : ''}>
                                            {formatOdds(prop.under_price)}
                                        </TableCell>
                                        <TableCell>{prop.bookmaker}</TableCell>
                                        <TableCell>
                                            <div className="flex gap-2">
                                                <Button
                                                    size="xs"
                                                    variant="secondary"
                                                    icon={Brain}
                                                    loading={analyzing === prop.id}
                                                    onClick={() => analyzeProp(prop)}
                                                >
                                                    Analyze
                                                </Button>
                                                <Button size="xs" variant="light" icon={Plus}>
                                                    Add to SGP
                                                </Button>
                                            </div>
                                        </TableCell>
                                    </TableRow>
                                    {analyses[prop.id] && (
                                        <TableRow>
                                            <TableCell colSpan={7}>
                                                <Card className="bg-blue-50 border-blue-200">
                                                    <div className="flex justify-between items-start">
                                                        <div className="flex-1">
                                                            <Text className="font-medium text-blue-900 mb-2">
                                                                AI Analysis ({analyses[prop.id].model_used})
                                                            </Text>
                                                            <Text className="text-blue-800 whitespace-pre-wrap">
                                                                {analyses[prop.id].analysis}
                                                            </Text>
                                                        </div>
                                                        <div className="text-right">
                                                            {analyses[prop.id].probability && (
                                                                <Badge color="blue" size="lg">
                                                                    {(analyses[prop.id].probability! * 100).toFixed(0)}% prob
                                                                </Badge>
                                                            )}
                                                            <Text className="text-xs text-gray-500 mt-2">
                                                                {analyses[prop.id].latency_ms}ms
                                                            </Text>
                                                        </div>
                                                    </div>
                                                </Card>
                                            </TableCell>
                                        </TableRow>
                                    )}
                                </>
                            ))}
                        </TableBody>
                    </Table>
                </Card>
            )}
        </div>
    );
}
