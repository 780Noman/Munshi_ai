-- Demo tenant: "Glow Salon" (salon vertical) — used by tests and local dev.
-- Idempotent: fixed UUIDs, upsert semantics.

insert into businesses (id, name, vertical, phone_number_id, wa_display_number,
                        default_lang, status, plan, google_review_url)
values ('00000000-0000-0000-0000-00000000b001', 'Glow Salon', 'salon',
        '111111111111111', '+92 300 1234567', 'ur_roman', 'active', 'growth',
        'https://g.page/r/demo-review')
on conflict (id) do nothing;

insert into business_members (business_id, user_id, role, wa_phone)
values ('00000000-0000-0000-0000-00000000b001', null, 'owner', '+923001112233')
on conflict do nothing;

insert into services (id, business_id, name_en, name_ur, duration_min, price_paisa,
                      deposit_paisa, buffer_min, rebook_after_days)
values
 ('00000000-0000-0000-0000-00000000e001','00000000-0000-0000-0000-00000000b001',
  'Haircut','بال کٹوانا',45,150000,50000,15,28),
 ('00000000-0000-0000-0000-00000000e002','00000000-0000-0000-0000-00000000b001',
  'Hair Color','ہیئر کلر',120,800000,200000,15,56),
 ('00000000-0000-0000-0000-00000000e003','00000000-0000-0000-0000-00000000b001',
  'Facial','فیشل',60,350000,100000,10,42)
on conflict (id) do nothing;

insert into staff (id, business_id, name, title, services)
values
 ('00000000-0000-0000-0000-000000000f01','00000000-0000-0000-0000-00000000b001',
  'Sana','Senior Stylist',
  array['00000000-0000-0000-0000-00000000e001','00000000-0000-0000-0000-00000000e002']::uuid[]),
 ('00000000-0000-0000-0000-000000000f02','00000000-0000-0000-0000-00000000b001',
  'Hira','Aesthetician',
  array['00000000-0000-0000-0000-00000000e003','00000000-0000-0000-0000-00000000e001']::uuid[])
on conflict (id) do nothing;

-- Mon–Sat 10:00–20:00 (minutes since midnight, weekday 0=Monday)
insert into staff_hours (staff_id, weekday, start_min, end_min)
select s.id, w, 600, 1200
from staff s, generate_series(0, 5) w
where s.business_id = '00000000-0000-0000-0000-00000000b001'
on conflict do nothing;

insert into kb_documents (business_id, title, content, lang) values
 ('00000000-0000-0000-0000-00000000b001','Location',
  'Glow Salon, 12-C Main Boulevard, Gulberg III, Lahore. Parking available.', 'en'),
 ('00000000-0000-0000-0000-00000000b001','Timings',
  'Monday to Saturday 10am–8pm. Closed Sunday. Friday: 12:30–2:30 break for Jummah.', 'en')
on conflict do nothing;

insert into templates (business_id, name, meta_template_name, category, lang, body, variables, meta_status)
values
 ('00000000-0000-0000-0000-00000000b001','appt_reminder_48h','appt_reminder_48h','utility','en',
  'Reminder: your {{1}} appointment at {{2}} is on {{3}}. Reply 1 to confirm, 2 to reschedule.',
  '["service","business","datetime"]','approved'),
 ('00000000-0000-0000-0000-00000000b001','appt_confirmed','appt_confirmed','utility','en',
  'Confirmed ✅ {{1}} at {{2}} on {{3}}. See you!',
  '["service","business","datetime"]','approved'),
 ('00000000-0000-0000-0000-00000000b001','deposit_request','deposit_request','utility','en',
  'To secure your {{1}} booking, please send the deposit of Rs {{2}} and reply with the TRX ID.',
  '["service","amount"]','approved')
on conflict (business_id, name) do nothing;

insert into subscriptions (business_id, plan, status, current_period_end)
values ('00000000-0000-0000-0000-00000000b001', 'growth', 'active', now() + interval '30 days')
on conflict (business_id) do nothing;
