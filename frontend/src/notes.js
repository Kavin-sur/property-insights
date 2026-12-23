// Short articles on how the predictions work. Every figure is read from the live models (`site`, from /api/meta) or the
// example flat (`ex`, from /api/example), so the articles stay right after an automatic update.
import { site, sgd, count, listOf, monthLabel, titleCase, flatLabel } from './api'

const pc = (n) => `${n.toFixed(1)}%`
const years = (y) => `${y} ${+y === 1 ? 'year' : 'years'}`

// How the value falls along the lease curve: the start, the end and the steepest step.
function leaseText(curve) {
  const steps = curve.slice(1).map(([y, v], i) => ({ from: curve[i][0], to: y, drop: curve[i][1] - v }))
  const worst = steps.reduce((a, b) => (b.drop > a.drop ? b : a))
  const [first, last] = [curve[0], curve.at(-1)]
  return `With ${first[0]} years left it would be worth about ${sgd(first[1])}, and with ${last[0]} years left about ${sgd(last[1])}. The steepest five-year fall is between ${worst.from} and ${worst.to} years.`
}

export function buildNotes(ex) {
  const { metrics, outlook, data_period: period, splits, new_mrt: { check: mrt } } = site.model
  const bt = Object.entries(outlook.backtest).sort((a, b) => a[0] - b[0])
  const from = outlook.backtest_from.slice(0, 4)
  const farthest = Math.max(...site.horizons)
  const mid = bt.find(([y]) => +y === 5) || bt.at(-1)
  const beats = bt.every(([, r]) => r.mean_abs_error_pct < Math.min(r.average_growth_mean_abs_error_pct, r.no_change_mean_abs_error_pct))
  const lead = ([, r]) => r.average_growth_mean_abs_error_pct - r.mean_abs_error_pct
  const closest = [...bt].sort((a, b) => lead(a) - lead(b))[0][0]
  const longest = ex?.future[0].horizons.at(-1)
  const ageing = longest?.breakdown.find((b) => b.key === 'ageing')
  const flat = ex ? `${flatLabel(ex.inputs_used.flat_type)} flat at ${titleCase(ex.inputs_used.address)}` : 'example flat'
  const lease = site.lease
  return [
  {
    id: 'testing',
    title: `How we test a ${farthest}-year prediction`,
    date: '10 Dec 2026',
    minutes: 6,
    field: 'coral',
    art: 'index',
    summary: `We pretend it is ${from}, make a forecast with only the data available then, and check it against what happened. Then we do it again for every quarter since.`,
    body: [
      ['p', `A price prediction is only useful if you know how far off it tends to be. For today’s price that is easy to measure: the valuation model never saw the ${count(metrics.test_sales)} sales from ${monthLabel(splits.test[0])} to ${monthLabel(splits.test[1])}, and its estimates for them were off by ${pc(metrics.mape * 100)} on average. Years ahead is harder, because the future has not happened yet.`],
      ['p', `So we test on the past. For every quarter from ${from}, we refit the market model using only the data up to that quarter. It then forecasts the HDB Resale Price Index ${listOf(site.horizons)} years ahead without knowing anything about the economy that followed: incomes and population grow at their 20-year averages, interest rates and new supply stay where they were, and no new cooling measures are assumed. Each forecast is compared with the index that was later recorded.`],
      ['table', [['Horizon', 'Our model', 'Long-run average growth', 'No change'],
        ...bt.map(([y, r]) => [years(y), pc(r.mean_abs_error_pct), pc(r.average_growth_mean_abs_error_pct), pc(r.no_change_mean_abs_error_pct)])]],
      ['p', `The two right-hand columns are simple forecasts anyone could make: prices keep growing at their average rate since ${outlook.history_from.slice(0, 4)}, or prices stay where they are. A model that cannot beat them is not worth showing. ${beats ? `Ours does at every horizon; its lead over long-run growth is smallest at ${years(closest)}.` : 'Ours does at most horizons; the table shows where it does not.'}`],
      ['h', 'What made the difference'],
      ['p', 'Our first model estimated how strongly prices follow household incomes from the data alone. With only a decade of history at the earliest test dates, it concluded that they barely do, and kept predicting too low. Fixing that link, so prices follow incomes over the long run, cut the 5-year error by more than a third. Adding population growth helped too. Resale supply from flats reaching their 5-year minimum occupation period sounded promising but made the earlier forecasts worse, so it is not in the model.'],
      ['h', 'What the numbers mean for you'],
      ['p', `An average error of ${pc(mid[1].mean_abs_error_pct)} at ${years(mid[0])} is still large. That is why every prediction comes with a 90% range, taken from the same tests, and why the range widens the further ahead it looks. Read the range first and the middle figure second.`],
    ],
  },
  {
    id: 'mrt',
    title: 'What a new MRT station adds to a flat’s price',
    date: '10 Dec 2026',
    minutes: 4,
    field: 'sky',
    art: 'mrt',
    summary: `When past stations opened, flats that gained a nearer station rose about ${mrt.observed_pct}% more than others in their town. Our predictions use that figure.`,
    body: [
      ['p', `Distance to the nearest MRT station is one of the factors the valuation model uses, and ${site.stations.to_come} more stations are due to open by ${site.stations.last_year}. So a prediction should know which stations will be open by its date.`],
      ['p', `Our station list has the opening date of every station that has opened since ${monthLabel(site.stations.after)} or has been announced, taken from LTA’s news releases, with locations from the URA Master Plan 2025. When a prediction looks ahead to a date after a station opens, the station counts.`],
      ['h', 'How much is a station worth?'],
      ...(mrt.blocks ? [
        ['p', `The valuation model learned the effect of distance from past sales, so the obvious answer is to ask it. We check that against what actually happened. Between ${monthLabel(mrt.first_opening)} and ${monthLabel(mrt.last_opening)}, new stations brought the nearest MRT at least ${mrt.min_cut_km * 1000} m closer to ${mrt.blocks} blocks we can measure. We compare their prices, before and after opening, with other flats of the same type in the same town.`],
        ['p', `They rose ${mrt.observed_pct}% more, with a 95% range of ${mrt.observed_ci_pct[0]}% to ${mrt.observed_ci_pct[1]}%.${mrt.model_implied_pct ? ` The valuation model alone would have said ${mrt.model_implied_pct}%.` : ''} Buyers may price a station in before it opens, so less of the gain arrives on the day.`],
        ['p', `So when an announced station brings a flat’s nearest MRT at least ${mrt.min_cut_km * 1000} m closer, we add ${mrt.observed_pct}% from the opening date, not the model’s figure. The gain is measured again each time new sales are added, and if LTA moves a date, the gain moves with it.`],
      ] : [['p', 'There are not enough recorded sales around past openings to measure the gain, so for now predictions do not add one.']]),
    ],
  },
  {
    id: 'lease',
    title: 'How the remaining lease shapes a flat’s price',
    date: '10 Dec 2026',
    minutes: 3,
    field: 'sun',
    art: 'lease',
    summary: 'HDB flats are sold on 99-year leases, so every flat is worth a little less each year, all else equal. The valuation model shows how much.',
    body: [
      ['p', 'Every HDB flat comes with a 99-year lease that started when the block was completed. As the years left fall, so does what buyers will pay, and that is a separate effect from the market going up or down.'],
      ['p', `To isolate it, we ask the valuation model to price the same flat with different leases left, keeping its size, storey, town and location fixed, at today’s market level. The chart shows the result for a ${flat}. ${ex ? leaseText(ex.lease_curve) : ''}`],
      ['p', `Every future prediction includes this effect: the flat is aged to the target date before the market change is applied.${ageing ? ` For the example flat, ${longest.years} years of ageing changes the price by about ${sgd(Math.abs(ageing.effect_sgd))} at today’s prices.` : ''}`],
      ['h', 'Where the model runs out of data'],
      ['p', `Only ${(lease.share_below * 100).toFixed(1)}% of the ${count(period.sales)} resale flats in our data had less than ${lease.min_seen} years left, so the model has little to learn from below that, and it almost certainly understates the decline. When a prediction takes a flat below ${lease.min_seen} years, the app says so.`],
    ],
  },
  ]
}
