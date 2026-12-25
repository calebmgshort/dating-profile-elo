// Nobody younger can use the site. Mirrors the backend's MINIMUM_AGE.
export const MINIMUM_AGE = 18;

// Whole years from birthDate (ISO, e.g. "1995-06-15") to today. Mirrors the
// backend's age_on.
export function ageOn(birthDate: string, today: Date): number {
  const [year, month, day] = birthDate.split("-").map(Number);
  const beforeBirthday =
    today.getMonth() + 1 < month || (today.getMonth() + 1 === month && today.getDate() < day);
  return today.getFullYear() - year - (beforeBirthday ? 1 : 0);
}
