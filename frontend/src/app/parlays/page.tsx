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
    Select,
    SelectItem,
    Grid,
    Metric,
    ProgressBar,
} from '@tremor/react';
import { format } from 'date-fns';
import { Trash2, CheckCircle, XCircle, Clock } from 'lucide-react';
import { parlaysApi, Parlay } from '@/lib/api';

interface Stats {
    total_parlays: number;
    won: number;
    lost: number;
    pending: number;
    win_rate: number;
    total_staked: number;
    profit: number;
    roi: number;
}

export default function ParlaysPage() {
    const [parlays, setParlays] = useState<Parlay[]>([]);
    const [stats, setStats] = useState<Stats | null>(null);
    const [statusFilter, setStatusFilter] = useState('all');
    const [loading, setLoading] = useState(true);
    const [expandedParlay, setExpandedParlay] = useState<number | null>(null);

    const fetchData = async () => {
        setLoading(true);
        try {
            const [parlaysRes, statsRes] = await Promise.all([
                parlaysApi.getParlays(statusFilter === 'all' ? undefined : statusFilter),
                parlaysApi.getStats(),
            ]);
            setParlays(parlaysRes.data);
            setStats(statsRes.data);
        } catch (error) {
            console.error('Failed to fetch data:', error);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        fetchData();
    }, [statusFilter]);

    const updateResult = async (id: number, status: string) => {
        try {
            await parlaysApi.updateResult(id, status);
            fetchData();
        } catch (error) {
            console.error('Failed to update result:', error);
        }
    };

    const deleteParlay = async (id: number) => {
        if (!confirm('Are you sure you want to delete this parlay?')) return;
        try {
            await parlaysApi.deleteParlay(id);
            fetchData();
        } catch (error) {
            console.error('Failed to delete parlay:', error);
        }
    };

    const formatOdds = (odds: number) => {
        return odds > 0 ? `+${odds}` : odds.toString();
    };

    const getStatusBadge = (status: string) => {
        switch (status) {
            case 'won':
                return <Badge color="green" icon={CheckCircle}>Won</Badge>;
            case 'lost':
                return <Badge color="red" icon={XCircle}>Lost</Badge>;
            default:
                return <Badge color="gray" icon={Clock}>Pending</Badge>;
        }
    };

    if (loading) {
        return (
            <div className="space-y-6">
                <Title>My Parlays</Title>
                <div className="animate-pulse space-y-4">
                    {[1, 2, 3].map((i) => (
                        <div key={i} className="h-24 bg-gray-200 rounded"></div>
                    ))}
                </div>
            </div>
        );
    }

    return (
        <div className="space-y-6">
            <div>
                <Title>My Parlays</Title>
                <Text>Track your parlays and record results</Text>
            </div>

            {/* Stats */}
            <Grid numItemsMd={2} numItemsLg={4} className="gap-4">
                <Card decoration="top" decorationColor="blue">
                    <Text>Total Parlays</Text>
                    <Metric>{stats?.total_parlays || 0}</Metric>
                    <div className="flex gap-2 mt-2">
                        <Badge color="green">{stats?.won || 0} W</Badge>
                        <Badge color="red">{stats?.lost || 0} L</Badge>
                        <Badge color="gray">{stats?.pending || 0} P</Badge>
                    </div>
                </Card>

                <Card decoration="top" decorationColor="green">
                    <Text>Win Rate</Text>
                    <Metric>{stats?.win_rate?.toFixed(1) || 0}%</Metric>
                    <ProgressBar value={stats?.win_rate || 0} color="green" className="mt-2" />
                </Card>

                <Card decoration="top" decorationColor={stats?.profit && stats.profit >= 0 ? 'green' : 'red'}>
                    <Text>Profit/Loss</Text>
                    <Metric className={stats?.profit && stats.profit >= 0 ? 'text-green-600' : 'text-red-600'}>
                        ${stats?.profit?.toFixed(2) || '0.00'}
                    </Metric>
                </Card>

                <Card decoration="top" decorationColor="purple">
                    <Text>ROI</Text>
                    <Metric className={stats?.roi && stats.roi >= 0 ? 'text-green-600' : 'text-red-600'}>
                        {stats?.roi?.toFixed(1) || 0}%
                    </Metric>
                    <Text className="text-xs text-gray-500 mt-1">
                        ${stats?.total_staked?.toFixed(2) || 0} staked
                    </Text>
                </Card>
            </Grid>

            {/* Filters */}
            <Card>
                <div className="flex gap-4">
                    <Select
                        value={statusFilter}
                        onValueChange={setStatusFilter}
                        className="w-40"
                    >
                        <SelectItem value="all">All Parlays</SelectItem>
                        <SelectItem value="pending">Pending</SelectItem>
                        <SelectItem value="won">Won</SelectItem>
                        <SelectItem value="lost">Lost</SelectItem>
                    </Select>
                </div>
            </Card>

            {/* Parlays List */}
            {parlays.length === 0 ? (
                <Card>
                    <div className="text-center py-8 text-gray-500">
                        <p>No parlays found. Build your first parlay in the SGP Builder!</p>
                    </div>
                </Card>
            ) : (
                <div className="space-y-4">
                    {parlays.map((parlay) => (
                        <Card
                            key={parlay.id}
                            className="hover:shadow-lg transition-shadow cursor-pointer"
                            onClick={() => setExpandedParlay(expandedParlay === parlay.id ? null : parlay.id)}
                        >
                            <div className="flex justify-between items-start">
                                <div>
                                    <div className="flex items-center gap-3 mb-2">
                                        {getStatusBadge(parlay.status)}
                                        <Text className="text-gray-500">
                                            {format(new Date(parlay.created_at), 'MMM d, yyyy h:mm a')}
                                        </Text>
                                    </div>
                                    <Title className="text-lg">{parlay.name || `Parlay #${parlay.id}`}</Title>
                                    <Text className="text-gray-600 mt-1">
                                        {parlay.legs.length} legs • {formatOdds(parlay.total_odds)} odds
                                    </Text>
                                </div>
                                <div className="text-right">
                                    <Text className="text-sm text-gray-500">Stake: ${parlay.stake?.toFixed(2) || 0}</Text>
                                    <Text className="font-bold text-lg text-green-600">
                                        ${parlay.potential_payout?.toFixed(2) || 0}
                                    </Text>
                                    {parlay.ai_probability && (
                                        <Badge color="blue" className="mt-1">
                                            {(parlay.ai_probability * 100).toFixed(0)}% AI prob
                                        </Badge>
                                    )}
                                </div>
                            </div>

                            {/* Expanded View */}
                            {expandedParlay === parlay.id && (
                                <div className="mt-4 pt-4 border-t" onClick={(e) => e.stopPropagation()}>
                                    <Text className="font-medium mb-2">Legs:</Text>
                                    <Table>
                                        <TableHead>
                                            <TableRow>
                                                <TableHeaderCell>Type</TableHeaderCell>
                                                <TableHeaderCell>Selection</TableHeaderCell>
                                                <TableHeaderCell>Odds</TableHeaderCell>
                                            </TableRow>
                                        </TableHead>
                                        <TableBody>
                                            {parlay.legs.map((leg, index) => (
                                                <TableRow key={leg.id || index}>
                                                    <TableCell>
                                                        <Badge>{leg.bet_type}</Badge>
                                                    </TableCell>
                                                    <TableCell>
                                                        <Text className="font-medium">{leg.selection}</Text>
                                                        {leg.player_name && (
                                                            <Text className="text-xs text-gray-500">
                                                                {leg.player_name} - {leg.prop_market} {leg.prop_line}
                                                            </Text>
                                                        )}
                                                    </TableCell>
                                                    <TableCell>{formatOdds(leg.odds)}</TableCell>
                                                </TableRow>
                                            ))}
                                        </TableBody>
                                    </Table>

                                    {parlay.ai_analysis && (
                                        <div className="mt-4 p-3 bg-blue-50 rounded-lg">
                                            <Text className="font-medium text-blue-900 mb-1">AI Analysis:</Text>
                                            <Text className="text-sm text-blue-800">{parlay.ai_analysis}</Text>
                                        </div>
                                    )}

                                    {/* Actions */}
                                    {parlay.status === 'pending' && (
                                        <div className="mt-4 flex gap-2">
                                            <Button
                                                size="xs"
                                                color="green"
                                                icon={CheckCircle}
                                                onClick={() => updateResult(parlay.id, 'won')}
                                            >
                                                Mark Won
                                            </Button>
                                            <Button
                                                size="xs"
                                                color="red"
                                                icon={XCircle}
                                                onClick={() => updateResult(parlay.id, 'lost')}
                                            >
                                                Mark Lost
                                            </Button>
                                            <Button
                                                size="xs"
                                                variant="secondary"
                                                color="red"
                                                icon={Trash2}
                                                onClick={() => deleteParlay(parlay.id)}
                                            >
                                                Delete
                                            </Button>
                                        </div>
                                    )}
                                </div>
                            )}
                        </Card>
                    ))}
                </div>
            )}
        </div>
    );
}
