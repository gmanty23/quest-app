// Fixed simulated coordinates belong to quests, never to their slot on the board.
const coordinates: Record<string, { x: number; y: number }> = {
  q1: { x: 25, y: 22 }, q2: { x: 70, y: 30 }, q3: { x: 18, y: 51 }, q4: { x: 77, y: 61 }, q5: { x: 42, y: 72 },
  q6: { x: 18, y: 30 }, q7: { x: 62, y: 19 }, q8: { x: 32, y: 57 }, q9: { x: 80, y: 48 }, q10: { x: 62, y: 75 },
  q11: { x: 45, y: 26 }, q12: { x: 30, y: 18 }, q13: { x: 73, y: 23 }, q14: { x: 22, y: 62 }, q15: { x: 78, y: 70 }, q16: { x: 57, y: 58 },
  q17: { x: 48, y: 47 },
};

export function questMapPosition(id: string) {
  return coordinates[id] ?? { x: 50, y: 35 };
}