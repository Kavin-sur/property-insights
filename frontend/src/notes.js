// Short articles on how the predictions work. Figures come from the back-tests and checks in the backend
// (app/outlook.py, app/estimator.py MRT_CHECK, and the valuation model's test set).
export const NOTES = [
  {
    id: 'testing',
    title: 'How we test a 10-year prediction',
    date: '10 Dec 2026',
    minutes: 6,
    field: 'coral',
    art: 'index',
    summary: 'We pretend it is 2005, make a forecast with only the data available then, and check it against what happened. Then we do it again for every quarter since.',
    body: [
      ['p', 'A price prediction is only useful if you know how far off it tends to be. For today’s price that is easy to measure: the valuation model never saw the 17,905 sales from July 2023 to March 2024, and its estimates for them were off by 3.9% on average. Ten years ahead is harder, because the future has not happened yet.'],
      ['p', 'So we test on the past. For every quarter from 2005, we refit the market model using only the data up to that quarter. It then forecasts the HDB Resale Price Index 1, 3, 5 and 10 years ahead without knowing anything about the economy that followed: incomes and population grow at their 20-year averages, interest rates and new supply stay where they were, and no new cooling measures are assumed. Each forecast is compared with the index that was later recorded.'],
      ['table', [['Horizon', 'Our model', 'Long-run average growth', 'No change'],
        ['1 year', '4.1%', '5.6%', '6.5%'], ['3 years', '10.1%', '17.2%', '20.4%'], ['5 years', '17.6%', '27.2%', '32.4%'], ['10 years', '25.7%', '29.0%', '40.5%']]],
      ['p', 'The two right-hand columns are simple forecasts anyone could make: prices keep growing at their average rate since 1995, or prices stay where they are. A model that cannot beat them is not worth showing. Ours does at every horizon, although for forecasts made from 2013 onwards the long-run average was better at 10 years.'],
      ['h', 'What made the difference'],
      ['p', 'Our first model estimated how strongly prices follow household incomes from the data alone. With only a decade of history at the earliest test dates, it concluded that they barely do, and kept predicting too low. Fixing that link, so prices follow incomes over the long run, cut the 5-year error from 31% to 18%. Adding population growth helped too. Resale supply from flats reaching their 5-year minimum occupation period sounded promising but made the earlier forecasts worse, so it is not in the model.'],
      ['h', 'What the numbers mean for you'],
      ['p', 'An average error of 17.6% at five years is still large. That is why every prediction comes with a 90% range, taken from the same tests, and why the range widens the further ahead it looks. Read the range first and the middle figure second.'],
    ],
  },
  {
    id: 'mrt',
    title: 'What a new MRT station adds to a flat’s price',
    date: '10 Dec 2026',
    minutes: 4,
    field: 'sky',
    art: 'mrt',
    summary: 'When stations opened between 2019 and 2022, flats that gained a nearer station rose about 2% more than the rest of their town. Our predictions use that figure.',
    body: [
      ['p', 'Distance to the nearest MRT station is one of the factors the valuation model uses, and over the next ten years 39 more stations are due to open, on the Jurong Region Line, the Cross Island Line and others. So a prediction for 2030 should know which stations will be open by then.'],
      ['p', 'Our station list has the opening date of every station that has opened since November 2022 or has been announced, taken from LTA’s news releases, with locations from the URA Master Plan 2025. When a prediction looks ahead to a date after a station opens, the station counts.'],
      ['h', 'How much is a station worth?'],
      ['p', 'The valuation model learned the effect of distance from past sales, so the obvious answer is to ask it. We checked that against what actually happened. Between November 2019 and November 2022, Canberra and the first three stages of the Thomson-East Coast Line opened. We took the 151 blocks whose nearest station came at least 300 m closer and compared their prices, before and after opening, with other flats of the same type in the same town.'],
      ['p', 'They rose 2.1% more, with a 95% confidence interval of 0.8% to 3.4%. The model would have said 3.9%. Blocks that came more than a kilometre closer gained about the same, 2.0%, where the model said 4.7%. Buyers seem to price a station in long before it opens, so less of the gain arrives on the day.'],
      ['p', 'So when an announced station brings a flat’s nearest MRT at least 300 m closer, we add 2.1% from the opening date, not the model’s larger figure. If LTA moves a date, the gain moves with it.'],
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
      ['p', 'To isolate it, we ask the valuation model to price the same flat with different leases left, keeping its size, storey, town and location fixed, at today’s market level. The chart shows the result for a 4-room flat at 275 Tampines St 22. Value falls fastest between about 95 and 80 years left, levels off between about 75 and 65, and falls again below that.'],
      ['p', 'Every future prediction includes this effect: the flat is aged to the target date before the market change is applied. For the Tampines flat, ten years of ageing takes about S$62,000 off at today’s prices.'],
      ['h', 'Where the model runs out of data'],
      ['p', 'Fewer than 0.4% of the resale flats in our data had less than 45 years left, so the model has little to learn from below that. Its curve goes flat there, which almost certainly understates the decline. When a prediction takes a flat below 45 years, the app says so.'],
    ],
  },
]

export const noteById = (id) => NOTES.find((n) => n.id === id)
