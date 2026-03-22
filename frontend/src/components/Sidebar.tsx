'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { clsx } from 'clsx';
import {
    Home,
    Calendar,
    TrendingUp,
    Users,
    Brain,
    Settings,
    Zap,
    BarChart3,
} from 'lucide-react';

const navigation = [
    { name: 'Dashboard', href: '/', icon: Home },
    { name: 'Games', href: '/games', icon: Calendar },
    { name: 'Props', href: '/props', icon: Users },
    { name: 'SGP Builder', href: '/sgp', icon: Zap },
    { name: 'Game Insights', href: '/insights', icon: BarChart3 },
    { name: 'My Parlays', href: '/parlays', icon: TrendingUp },
    { name: 'AI Analysis', href: '/analysis', icon: Brain },
    { name: 'Settings', href: '/settings', icon: Settings },
];

export default function Sidebar() {
    const pathname = usePathname();

    return (
        <div className="flex flex-col w-64 bg-gray-900 text-white">
            {/* Logo */}
            <div className="flex items-center h-16 px-6 border-b border-gray-800">
                <Zap className="h-8 w-8 text-blue-500" />
                <span className="ml-2 text-xl font-bold">Parlay AI</span>
            </div>

            {/* Navigation */}
            <nav className="flex-1 px-4 py-4 space-y-1">
                {navigation.map((item) => {
                    const isActive = pathname === item.href;
                    return (
                        <Link
                            key={item.name}
                            href={item.href}
                            className={clsx(
                                'flex items-center px-4 py-3 text-sm font-medium rounded-lg transition-colors',
                                isActive
                                    ? 'bg-blue-600 text-white'
                                    : 'text-gray-300 hover:bg-gray-800 hover:text-white'
                            )}
                        >
                            <item.icon className="mr-3 h-5 w-5" />
                            {item.name}
                        </Link>
                    );
                })}
            </nav>

            {/* Footer */}
            <div className="p-4 border-t border-gray-800">
                <div className="text-xs text-gray-500">
                    <p>Powered by DeepSeek</p>
                    <p className="mt-1">v1.0.0</p>
                </div>
            </div>
        </div>
    );
}
