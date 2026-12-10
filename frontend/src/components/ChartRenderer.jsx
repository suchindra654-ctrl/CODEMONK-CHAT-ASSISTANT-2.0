import {
    ResponsiveContainer,
    BarChart,
    Bar,
    LineChart,
    Line,
    PieChart,
    Pie,
    Cell,
    XAxis,
    YAxis,
    Label,
    CartesianGrid,
    Tooltip,
    Legend
} from "recharts";

const COLORS = [
    "#2563eb",
    "#0d9488",
    "#7c3aed",
    "#ea580c",
    "#0891b2",
    "#db2777",
    "#65a30d"
];

export default function ChartRenderer({ chart }) {
    if (!chart || typeof chart !== "object") {
        return null;
    }

    const supportedTypes = ["bar", "line", "pie"];
    if (!supportedTypes.includes(chart.chart_type)) {
        return (
            <div className="my-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
                Unsupported chart type: {chart.chart_type || "unknown"}
            </div>
        );
    }

    if (!Array.isArray(chart.data) || chart.data.length === 0) {
        return (
            <div className="my-4 rounded-xl border border-gray-200 bg-white p-4 text-sm text-gray-500">
                No chart data is available for this request.
            </div>
        );
    }

    const {
        chart_type,
        title,
        x_key,
        y_key,
        data,
        unit
    } = chart;

    const formatValue = (value) => {
        if (unit === "INR") {
            return `₹${Number(value).toLocaleString("en-IN")}`;
        }

        return `${Number(value).toLocaleString("en-IN")}`;
    };

    return (
        <div className="my-4 w-full rounded-xl border border-gray-200 bg-white p-4 shadow-sm">
            <h3 className="mb-4 text-base font-semibold text-gray-800">
                {title || "Chart"}
            </h3>

            <div className="h-80 w-full">
                <ResponsiveContainer width="100%" height="100%">

                    {chart_type === "bar" ? (
                        <BarChart
                            data={data}
                            margin={{
                                top: 10,
                                right: 20,
                                left: 45,
                                bottom: 70
                            }}
                        >
                            <CartesianGrid strokeDasharray="3 3" />

                            <XAxis
                                dataKey={x_key}
                                angle={-25}
                                textAnchor="end"
                                interval={0}
                                height={75}
                            >
                                <Label
                                    value={x_key}
                                    offset={-55}
                                    position="insideBottom"
                                />
                            </XAxis>

                            <YAxis>
                                <Label
                                    value={y_key}
                                    angle={-90}
                                    position="insideLeft"
                                />
                            </YAxis>

                            <Tooltip
                                formatter={(value) => formatValue(value)}
                            />

                            <Legend />

                            <Bar
                                dataKey={y_key}
                                name={title || y_key}
                                fill="#2563eb"
                                radius={[5, 5, 0, 0]}
                            />
                        </BarChart>
                    ) : chart_type === "line" ? (
                        <LineChart
                            data={data}
                            margin={{
                                top: 10,
                                right: 20,
                                left: 45,
                                bottom: 35
                            }}
                        >
                            <CartesianGrid strokeDasharray="3 3" />

                            <XAxis dataKey={x_key}>
                                <Label
                                    value={x_key}
                                    offset={-20}
                                    position="insideBottom"
                                />
                            </XAxis>

                            <YAxis>
                                <Label
                                    value={y_key}
                                    angle={-90}
                                    position="insideLeft"
                                />
                            </YAxis>

                            <Tooltip
                                formatter={(value) => formatValue(value)}
                            />

                            <Legend />

                            <Line
                                type="monotone"
                                dataKey={y_key}
                                name={title || y_key}
                                stroke="#0d9488"
                                strokeWidth={3}
                                dot={{ r: 4 }}
                            />
                        </LineChart>
                    ) : chart_type === "pie" ? (
                        <PieChart>
                            <Pie
                                data={data}
                                dataKey={y_key}
                                nameKey={x_key}
                                cx="50%"
                                cy="50%"
                                outerRadius={105}
                                label
                            >
                                {data.map((entry, index) => (
                                    <Cell
                                        key={`cell-${index}`}
                                        fill={COLORS[index % COLORS.length]}
                                    />
                                ))}
                            </Pie>

                            <Tooltip
                                formatter={(value) => formatValue(value)}
                            />

                            <Legend />
                        </PieChart>
                    ) : null}

                </ResponsiveContainer>
            </div>

            <p className="mt-2 text-xs text-gray-500">
                {unit === "INR" ? "Values in Indian Rupees (₹)" : unit || ""}
            </p>
        </div>
    );
}