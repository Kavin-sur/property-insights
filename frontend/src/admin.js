// Shared by the admin pages
export const when = (iso) => (iso ? new Date(iso).toLocaleString('en-SG', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—')

// Entries of the admin log in plain words
export const ACTIONS = {
  update_user: 'Changed access or plan', edit_details: 'Edited details', change_email: 'Changed email', send_reset: 'Sent password reset',
  sign_out: 'Signed out everywhere', delete_user: 'Deleted account',
  add_category: 'Added category', edit_category: 'Edited category', retire_category: 'Retired category', restore_category: 'Restored category',
}
