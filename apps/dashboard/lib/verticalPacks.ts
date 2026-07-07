/** Vertical starter packs (D9): one-click seed of services/FAQ/templates for
 * salon / clinic / academy — owner edits, doesn't start from blank. */

export interface PackService {
  name_en: string;
  name_ur: string;
  duration_min: number;
  price_paisa: number;
  deposit_paisa: number;
  buffer_min: number;
  rebook_after_days: number | null;
}

export interface VerticalPack {
  vertical: 'salon' | 'clinic' | 'academy';
  label: string;
  services: PackService[];
  kb: { title: string; content: string; lang: string }[];
}

export const PACKS: VerticalPack[] = [
  {
    vertical: 'salon',
    label: 'Salon / Aesthetic Clinic',
    services: [
      { name_en: 'Haircut', name_ur: 'بال کٹوانا', duration_min: 45, price_paisa: 150000, deposit_paisa: 50000, buffer_min: 15, rebook_after_days: 28 },
      { name_en: 'Hair Color', name_ur: 'ہیئر کلر', duration_min: 120, price_paisa: 800000, deposit_paisa: 200000, buffer_min: 15, rebook_after_days: 56 },
      { name_en: 'Facial', name_ur: 'فیشل', duration_min: 60, price_paisa: 350000, deposit_paisa: 100000, buffer_min: 10, rebook_after_days: 42 },
      { name_en: 'Mehndi', name_ur: 'مہندی', duration_min: 90, price_paisa: 500000, deposit_paisa: 150000, buffer_min: 10, rebook_after_days: null },
    ],
    kb: [
      { title: 'Timings', content: 'Monday to Saturday 10am-8pm. Closed Sunday. Friday 12:30-2:30 Jummah break.', lang: 'en' },
      { title: 'Bridal packages', content: 'Bridal packages available on request — ask for a consultation booking.', lang: 'en' },
    ],
  },
  {
    vertical: 'clinic',
    label: 'Dental / Derma / General Clinic',
    services: [
      { name_en: 'Consultation', name_ur: 'معائنہ', duration_min: 20, price_paisa: 200000, deposit_paisa: 50000, buffer_min: 5, rebook_after_days: null },
      { name_en: 'Scaling & Polishing', name_ur: 'اسکیلنگ', duration_min: 45, price_paisa: 600000, deposit_paisa: 150000, buffer_min: 10, rebook_after_days: 180 },
      { name_en: 'Follow-up', name_ur: 'فالو اپ', duration_min: 15, price_paisa: 100000, deposit_paisa: 0, buffer_min: 5, rebook_after_days: null },
    ],
    kb: [
      { title: 'Timings', content: 'Monday to Saturday 5pm-10pm. Closed Sunday.', lang: 'en' },
      { title: 'Reports', content: 'Please bring previous prescriptions and reports to your appointment.', lang: 'en' },
    ],
  },
  {
    vertical: 'academy',
    label: 'Academy / Tuition Center',
    services: [
      { name_en: 'Demo Class', name_ur: 'ڈیمو کلاس', duration_min: 60, price_paisa: 0, deposit_paisa: 0, buffer_min: 0, rebook_after_days: null },
      { name_en: 'Counseling Session', name_ur: 'کونسلنگ', duration_min: 30, price_paisa: 0, deposit_paisa: 0, buffer_min: 0, rebook_after_days: null },
    ],
    kb: [
      { title: 'Programs', content: 'Matric, FSc, O/A Levels coaching. Morning and evening batches.', lang: 'en' },
      { title: 'Fees', content: 'Monthly fee depends on program — book a counseling session for details.', lang: 'en' },
    ],
  },
];
