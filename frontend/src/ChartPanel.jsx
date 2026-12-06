import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart,
  ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis,
} from 'recharts'

const COLORS = ['#2b6d59', '#d29b55', '#7191bd', '#c87964', '#8d78b7', '#52a18c']

export default function ChartPanel({ chart }) {
  if (!chart || !Array.isArray(chart.data)) return null
  const rows = chart.data.map((point) => chart.type === 'scatter'
    ? { x: Number(point.x), y: Number(point.y) }
    : { label: String(point.label ?? ''), value: Number(point.value) })
    .filter((point) => chart.type === 'scatter' ? Number.isFinite(point.x) && Number.isFinite(point.y) : Number.isFinite(point.value))
  if (!rows.length) return null
  const common = <><CartesianGrid stroke="#e9eeea" vertical={false} /><XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: '#75827b', fontSize: 11 }} /><YAxis tickLine={false} axisLine={false} tick={{ fill: '#75827b', fontSize: 11 }} /><Tooltip contentStyle={{ borderRadius: 12, border: '1px solid #e5ebe6' }} /><Legend /></>
  return <section className="chart-card" aria-label={`${chart.type} chart: ${chart.title}`}>
    <div className="chart-heading"><div><span className="eyebrow">DATA VISUALIZATION</span><h3>{chart.title || 'Analysis'}</h3></div><span className="chart-type">{chart.type}</span></div>
    <div className="chart-canvas"><ResponsiveContainer width="100%" height="100%">
      {chart.type === 'bar' ? <BarChart data={rows}>{common}<Bar dataKey="value" name={chart.y_label || chart.y_column} fill="#2b6d59" radius={[5, 5, 0, 0]} /></BarChart>
        : chart.type === 'line' ? <LineChart data={rows}>{common}<Line type="monotone" dataKey="value" name={chart.y_label || chart.y_column} stroke="#2b6d59" strokeWidth={3} dot={{ r: 3 }} /></LineChart>
          : chart.type === 'pie' ? <PieChart><Tooltip /><Legend /><Pie data={rows} dataKey="value" nameKey="label" outerRadius="72%" innerRadius={0} paddingAngle={0} stroke="#f5f7f4" strokeWidth={1}>{rows.map((_, index) => <Cell key={index} fill={COLORS[index % COLORS.length]} />)}</Pie></PieChart>
            : chart.type === 'scatter' ? <ScatterChart><CartesianGrid stroke="#e9eeea" /><XAxis type="number" dataKey="x" name={chart.x_label || chart.x_column} tick={{ fill: '#75827b', fontSize: 11 }} /><YAxis type="number" dataKey="y" name={chart.y_label || chart.y_column} tick={{ fill: '#75827b', fontSize: 11 }} /><Tooltip cursor={{ strokeDasharray: '3 3' }} /><Scatter data={rows} fill="#2b6d59" /></ScatterChart> : <div />}
    </ResponsiveContainer></div>
  </section>
}
