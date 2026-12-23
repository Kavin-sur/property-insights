// The sign-up and account profile: empty answers and the check that every required one is given.
export const EMPTY_PROFILE = {
  age_range: '', marital_status: '', gender: '', household_size: '', intent: '', budget_range: '',
  towns: [], flat_types: [], marketing_opt_in: false,
}

export const profileComplete = (p) =>
  ['age_range', 'marital_status', 'gender', 'household_size', 'intent', 'budget_range'].every((k) => p[k]) && p.towns.length > 0
