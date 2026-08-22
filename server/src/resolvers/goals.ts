import { Prisma, PrismaClient } from '@prisma/client';
import { buildConnection, fromGlobalId, toGlobalId } from '../relay.js';
import { DBMeal, MEAL_COLS, dayRange, mealToGql } from './meals.js';

// start_date/end_date are DATE columns rendered as 'YYYY-MM-DD' in SQL, so they
// stay plain strings here rather than becoming Dates on the driver side.
const GOAL_COLS = Prisma.sql`
  id, name,
  to_char(start_date, 'YYYY-MM-DD') AS start_date,
  to_char(end_date,   'YYYY-MM-DD') AS end_date,
  protein_g, carbs_g, fat_g, calories
`;

type DBGoal = {
  id: number;
  name: string;
  start_date: string;
  end_date: string;
  protein_g: number | null;
  carbs_g: number | null;
  fat_g: number | null;
  calories: number | null;
};

function goalToGql(g: DBGoal) {
  return {
    ...g,
    startDate: g.start_date,
    endDate: g.end_date,
  };
}

async function getMealsInRange(prisma: PrismaClient, goal: DBGoal): Promise<DBMeal[]> {
  return prisma.$queryRaw<DBMeal[]>`
    SELECT ${MEAL_COLS} FROM meals
    WHERE ${dayRange(goal.start_date, goal.end_date)}
    ORDER BY logged_at ASC
  `;
}

async function computeProgress(prisma: PrismaClient, goal: DBGoal) {
  const meals = await getMealsInRange(prisma, goal);
  return {
    protein: meals.reduce((s, m) => s + Number(m.protein_g), 0),
    carbs: meals.reduce((s, m) => s + Number(m.carbs_g), 0),
    fat: meals.reduce((s, m) => s + Number(m.fat_g), 0),
    calories: meals.reduce((s, m) => s + Number(m.calories ?? 0), 0),
  };
}

function computePace(goal: DBGoal, progress: { protein: number; carbs: number; fat: number; calories: number }) {
  const now = new Date();
  const startMs = new Date(goal.start_date).getTime();
  const endMs = new Date(goal.end_date).getTime();
  const totalMs = endMs - startMs + 86400000;
  const elapsedMs = Math.min(totalMs, Math.max(0, now.getTime() - startMs));
  const fraction = elapsedMs / totalMs;

  function pace(target: number | null, actual: number) {
    if (target === null) return null;
    const expected = target * fraction;
    const status = actual >= target ? 'ahead' : actual >= expected ? 'on_track' : 'behind';
    return { expected, actual, status };
  }

  return {
    protein: pace(goal.protein_g, progress.protein),
    carbs: pace(goal.carbs_g, progress.carbs),
    fat: pace(goal.fat_g, progress.fat),
    calories: pace(goal.calories, progress.calories),
  };
}

async function computeDailyBreakdown(prisma: PrismaClient, goal: DBGoal) {
  const meals = await getMealsInRange(prisma, goal);
  const byDay: Record<string, { protein: number; carbs: number; fat: number; calories: number }> = {};
  for (const m of meals) {
    const day = m.logged_at.slice(0, 10);
    if (!byDay[day]) byDay[day] = { protein: 0, carbs: 0, fat: 0, calories: 0 };
    byDay[day].protein += Number(m.protein_g);
    byDay[day].carbs += Number(m.carbs_g);
    byDay[day].fat += Number(m.fat_g);
    byDay[day].calories += Number(m.calories ?? 0);
  }
  return Object.entries(byDay)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, macros]) => ({ date, ...macros }));
}

export function goalResolvers(prisma: PrismaClient) {
  return {
    Query: {
      async activeGoals() {
        const today = new Date().toISOString().slice(0, 10);
        const goals = await prisma.$queryRaw<DBGoal[]>`
          SELECT ${GOAL_COLS} FROM goals
          WHERE start_date <= ${today}::date AND end_date >= ${today}::date
          ORDER BY start_date DESC
        `;
        return buildConnection(goals.map(goalToGql), 'Goal');
      },

      async goal(_: unknown, { id }: { id: string }) {
        const { id: numId } = fromGlobalId(id);
        const rows = await prisma.$queryRaw<DBGoal[]>`
          SELECT ${GOAL_COLS} FROM goals WHERE id = ${Number(numId)}
        `;
        return rows[0] ? goalToGql(rows[0]) : null;
      },

      async goals(_: unknown, args: { first?: number; last?: number }) {
        const take = args.first ?? args.last ?? 50;
        const goals = await prisma.$queryRaw<DBGoal[]>`
          SELECT ${GOAL_COLS} FROM goals ORDER BY start_date DESC LIMIT ${take}
        `;
        return buildConnection(goals.map(goalToGql), 'Goal');
      },
    },

    Goal: {
      id: (g: { id: number }) => toGlobalId('Goal', Number(g.id)),
      targets: (g: DBGoal) => ({
        protein: g.protein_g,
        carbs: g.carbs_g,
        fat: g.fat_g,
        calories: g.calories,
      }),
      async progress(g: DBGoal) {
        return computeProgress(prisma, g);
      },
      async pace(g: DBGoal) {
        const progress = await computeProgress(prisma, g);
        return computePace(g, progress);
      },
      async dailyBreakdown(g: DBGoal) {
        return computeDailyBreakdown(prisma, g);
      },
      async meals(g: DBGoal, args: { first?: number }) {
        const take = args.first ?? 50;
        const meals = await prisma.$queryRaw<DBMeal[]>`
          SELECT ${MEAL_COLS} FROM meals
          WHERE ${dayRange(g.start_date, g.end_date)}
          ORDER BY logged_at DESC LIMIT ${take}
        `;
        return buildConnection(meals.map(mealToGql), 'Meal');
      },
    },
  };
}
