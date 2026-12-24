import { site, listOf } from './api'

// Every feature of the product and the plan that includes it. One list for the landing page, the features page,
// its pricing table and the plans page, so they always agree with each other and with what the server allows.
// plan: 'free' = any registered account (Free plan), 'premium' = Premium only, 'partial' = basic version on Free.

export const featureGroups = () => [
  {
    id: 'today',
    title: 'Know what a flat is worth today',
    field: 'sun',
    intro: 'Enter a block or postal code and get a price for that flat, with the reasons behind it.',
    items: [
      { name: 'Today’s estimated price', plan: 'free', text: 'A price for the flat, with the range it will most likely fall in (a 9 in 10 chance).' },
      { name: 'What sets the price, in dollars', plan: 'free', text: 'How much the lease, floor, size, distance to the MRT and each other feature add or take away, each with a plain-English explanation.' },
      { name: 'A form that knows the block', plan: 'free', text: 'Only the flat types sold in that block, and storeys up to the highest one recorded.' },
      { name: 'Recent sales in the same block', plan: 'free', text: 'What the same flat type sold for nearby, next to the estimate.' },
    ],
  },
  {
    id: 'details',
    title: 'Describe your flat fully',
    field: 'mint',
    intro: 'Sellers know things the sale records do not. Add them, or skip them.',
    items: [
      { name: 'Extra property details', plan: 'free', text: 'Renovated kitchen or bathroom, new flooring, rewiring, built-in carpentry, air-conditioner units, the view, a corner unit and more. Each one adjusts the estimate and is shown separately.' },
      { name: 'Renovations that age', plan: 'free', text: 'Tell us the year the work was done. Its value wears off over its useful life, today and in every future year.' },
      { name: 'New categories as they come up', plan: 'free', text: 'Our team adds categories that owners ask for, so the list keeps growing.' },
    ],
  },
  {
    id: 'future',
    title: 'See where the price is heading',
    field: 'lilac',
    intro: `Predictions driven by Singapore’s economy, tested on forecasts made every quarter since ${site.model.outlook.backtest_from.slice(0, 4)}.`,
    items: [
      { name: `${listOf(site.free_horizons)}-year predictions`, plan: 'free', text: 'The likely price and its range, with how much comes from market growth and how much from the shorter lease.' },
      { name: `${listOf(site.premium_horizons)}-year predictions`, plan: 'premium', text: 'The long view for planning a sale, an upgrade or retirement.' },
      { name: 'New MRT stations counted from their opening date', plan: 'free', text: `${site.stations.total} new and announced stations. A flat gains when its station opens, not before.` },
      { name: 'Economic scenarios', plan: 'partial', free: 'Baseline', premium: `All ${site.scenarios.length}`, text: 'Compare the baseline with higher interest rates, a slowdown, stronger growth, tighter cooling measures or more new flats.' },
      { name: 'What drives the future price', plan: 'premium', text: 'The market growth split into GDP, interest rates, inflation, population, new supply and cooling measures.' },
      { name: 'National market outlook', plan: 'free', text: 'The HDB Resale Price Index, recorded and predicted.' },
    ],
  },
  {
    id: 'plan',
    title: 'Plan your sale or purchase',
    field: 'sky',
    intro: 'Tell us what you are looking for when you sign up. Your dashboard follows it.',
    items: [
      { name: 'A dashboard built from your profile', plan: 'free', text: 'The towns you follow and how their prices moved, towns within your budget, and the next step for buying, selling or investing.' },
      { name: 'HDB eligibility notes', plan: 'free', text: 'For buyers, the rules that apply to you, from your age and marital status, with links to HDB.' },
      { name: 'Save, label and reopen predictions', plan: 'free', text: 'Saved predictions keep their exact figures, so you can come back to them.' },
      { name: 'My properties', plan: 'free', text: 'Keep the flats you own or may buy. Update the details after a renovation and predict again; earlier results stay for comparison.' },
      { name: 'Offer check', plan: 'free', text: 'Enter an asking price to see how it compares with our estimate, the cash you may need and when its value could cover what you pay.' },
      { name: 'Compare towns side by side', plan: 'premium', text: 'Two or three towns by flat type: prices, price per sqm, lease left and their price history.' },
      { name: 'Compare flats side by side', plan: 'premium', text: 'Two or three of your flats, today and in the future, with the differences spelled out.' },
      { name: 'PDF report', plan: 'premium', text: 'A one-page summary of a prediction to keep, print or share.' },
    ],
  },
  {
    id: 'trust',
    title: 'Built to be trusted',
    field: 'blush',
    intro: 'Current data, tested models and full control of your account.',
    items: [
      { name: 'A secure account', plan: 'free', text: 'Sign up with your email and reset your password whenever you need to.' },
      { name: 'Data that stays up to date', plan: 'free', text: 'New HDB sales and price index figures are added every month.' },
      { name: 'Accuracy shown with every figure', plan: 'free', text: 'How close today’s estimate and each prediction usually are, tested on sales the model never saw.' },
      { name: 'Your data, your choice', plan: 'free', text: 'Edit your profile any time, or delete your account and everything saved with it.' },
    ],
  },
]

export const allFeatures = () => featureGroups().flatMap((g) => g.items)
export const PLAN_LABEL = { free: 'Free account', premium: 'Premium', partial: 'Free and Premium' }
