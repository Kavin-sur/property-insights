import { site } from './api'

// Short, plain explanations shown by the (i) icon next to each factor: what it means and how it moves the price.
// Today's factors are looked up by name; the steps to a future price by their key.
const INFO = {
  'Remaining lease': 'Years left on the 99-year HDB lease. Less lease left usually means a lower price, and the drop gets steeper as the lease runs down.',
  'Floor area': 'The size of the flat. Bigger flats cost more, although each extra square metre adds a little less.',
  'Flat type': 'The number of rooms, such as 4-room. Compared with flats of the same size, the type adds or takes away a little.',
  'Flat model': 'The HDB design, such as Model A, Improved or DBSS. Some designs are more sought after and sell for more.',
  'Storey level': 'How high up the flat is. Higher floors usually sell for more because of the views, light and less noise.',
  'Town': 'The HDB town. Towns closer to the city or with more amenities generally cost more.',
  'Exact location within the town': 'Where the block sits within its town. Some parts of a town are more popular than others.',
  'Distance to nearest MRT station': 'Straight-line distance to the closest MRT station. Flats nearer an MRT usually sell for more.',
  'Distance to the city centre': 'Distance to Raffles Place. Flats closer to the city centre generally cost more.',
  'Distance to nearest shopping mall': 'Distance to the closest mall. Being near a mall can add value because shops and food are close by.',
  'Primary schools nearby': 'How close the nearest primary school is and how many are within 1 km. Families often pay more to live near schools, as it gives priority in registration.',
  'All other features': 'Everything not listed above, combined. Each adds or takes away only a little on its own.',
  market: 'How much HDB resale prices as a whole are expected to rise or fall, based on incomes, interest rates, supply and other economic factors.',
  ageing: 'Every year the flat has one year less of its lease, which lowers its value a little.',
  details: 'Renovations and new fittings count less as they age. Each one wears off evenly over its useful life, from the year it was done.',
  gdp: 'How fast the economy grows. Faster growth raises incomes, which pushes prices up.',
  cpi: 'How fast prices in general rise. Higher inflation lifts incomes and property prices in dollar terms.',
  pop: 'How fast the population grows. More people means more demand for homes, which pushes prices up.',
  rate: 'Mortgage interest rates. Higher rates make loans cost more, which holds prices back.',
  supply: 'How many new HDB flats are completed. More new flats gives buyers more choice, which holds resale prices back.',
  cool: 'Government measures such as stamp duties and loan limits, used to slow price rises. New measures push prices down.',
  trend: 'Prices tend to move back in line with incomes over time, and recent rises or falls carry on for a while.',
}

const newMrt = () => `A new MRT station opening nearby. Flats near past openings gained about ${site.model.new_mrt.check.observed_pct}%, so it is added from the opening date.`

export const factorInfo = (f) => (f.key === 'new_mrt' ? newMrt() : null) || INFO[f.key] || INFO[f.name] || null
