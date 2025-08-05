import {
  Radar,
  RadarChart,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  ResponsiveContainer,
} from "recharts";

/**
 * Accepts either:
 *  - skills: [{ name, score }]
 *  - skillScores: [{ skill, score }]
 */
export default function SkillChart({ skills = [], skillScores = [] }) {
  // Prefer 'skills', fallback to 'skillScores' if empty
  const input = skills.length ? skills : skillScores;

  // Normalize data for the chart
  const data = input.map((item) => ({
    subject: item.name || item.skill,
    A: typeof item.score === "number" ? item.score / 10 : 0, // If score is 0-100, convert to 0-10 scale
    fullMark: 10,
  }));

  if (!input.length) {
    return (
      <div className="bg-white p-6 rounded-xl shadow-md mt-6 max-w-2xl mx-auto">
        <h2 className="text-2xl font-bold mb-4 text-center">Skill Assessment</h2>
        <div className="text-center text-gray-500">No skill data available.</div>
      </div>
    );
  }

  return (
    <div className="bg-white p-6 rounded-xl shadow-md mt-6 max-w-2xl mx-auto">
      <h2 className="text-2xl font-bold mb-4 text-center">Skill Assessment</h2>
      <div style={{ width: "100%", height: 400 }}>
        <ResponsiveContainer>
          <RadarChart cx="50%" cy="50%" outerRadius="80%" data={data}>
            <PolarGrid />
            <PolarAngleAxis dataKey="subject" />
            <PolarRadiusAxis angle={30} domain={[0, 10]} />
            <Radar
              name="Skill"
              dataKey="A"
              stroke="#8884d8"
              fill="#8884d8"
              fillOpacity={0.6}
            />
          </RadarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}