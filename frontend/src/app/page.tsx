'use client';

import { useEffect, useState } from 'react';
import {
    Card,
    Title,
    Text,
    Grid,
    Metric,
    Flex,
    Badge,
    ProgressBar,
} from '@tremor/react';
import { api } from '@/lib/api';
import GamesTable from '@/components/GamesTable';
import SystemStatus from '@/components/SystemStatus';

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

export default function Dashboard() {
    const [stats, setStats] = useState<Stats | null>(null);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        const fetchStats = async () => {
            try {
                const response = await api.get('/parlays/stats/summary');
                setStats(response.data);
            } catch (error) {
                console.error('Failed to fetch stats:', error);
            } finally {
                setLoading(false);
            }
        };

        fetchStats();
    }, []);

    return (
        <div className="space-y-6">
            <div>
                <Title>Dashboard</Title>
                <Text>AI-powered parlay builder with DeepSeek analysis</Text>
            </div>

            {/* System Status */}
            <SystemStatus />

            {/* Stats Grid */}
            <Grid numItemsMd={2} numItemsLg={4} className="gap-6">
                <Card decoration="top" decorationColor="blue">
                    <Flex justifyContent="between" alignItems="center">
                        <Text>Total Parlays</Text>
                        <Badge color="blue">{stats?.pending || 0} pending</Badge>
                    </Flex>
                    <Metric>{stats?.total_parlays || 0}</Metric>
                </Card>

                <Card decoration="top" decorationColor="green">
                    <Text>Win Rate</Text>
                    <Metric>{stats?.win_rate || 0}%</Metric>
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
                    <Metric>{stats?.roi || 0}%</Metric>
                </Card>
            </Grid>

            {/* Upcoming Games */}
            <Card>
                <Title>Upcoming Games</Title>
                <Text className="mb-4">NBA & NFL games with betting odds</Text>
                <GamesTable />
            </Card>
        </div>
    );
}
