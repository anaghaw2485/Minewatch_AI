import {
  Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { tooltipStyle } from "./helpers";
import { Card } from "./ui";

export default function ChangeChart({ analyses }) {
  const data = [...analyses].reverse().slice(-10).map((item, i) => ({
    name: `#${i + 1}`,
    change: Number(item.changed_area_percentage || 0),
  }));

  return (
    <Card className="p-5 sm:p-6">
      <h2 className="font-semibold text-lg">Change detection trend</h2>
      <p className="text-xs text-slate-500 mt-1 mb-5">Share of pixels marked as changed, last 10 analyses</p>
      <div className="h-64 sm:h-72">
        {data.length ? (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={{ left: -15, right: 5 }}>
              <defs>
                <linearGradient id="greenGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#10d99a" stopOpacity={0.4} />
                  <stop offset="100%" stopColor="#10d99a" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="#263b43" strokeDasharray="3 3" />
              <XAxis dataKey="name" stroke="#91a5b2" fontSize={12} />
              <YAxis stroke="#91a5b2" unit="%" fontSize={12} />
              <Tooltip contentStyle={tooltipStyle} formatter={value => [`${value}%`, "Changed"]} />
              <Area dataKey="change" stroke="#10d99a" fill="url(#greenGradient)" strokeWidth={3} />
            </AreaChart>
          </ResponsiveContainer>
        ) : (
          <div className="h-full flex items-center justify-center text-sm text-slate-500">
            No analyses yet
          </div>
        )}
      </div>
    </Card>
  );
}
