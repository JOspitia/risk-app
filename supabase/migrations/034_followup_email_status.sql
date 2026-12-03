-- Saving the follow-up and sending the email are separate operations: an SMTP
-- failure does not revert the append-only record.
create or replace function public.update_followup_email_status(
  p_followup_id uuid,
  p_status text
)
returns void
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
begin
  if auth.uid() is null or not security.user_has_permission('risks.manage') then
    raise exception 'Insufficient permission' using errcode = '42501';
  end if;
  if p_status not in ('sent', 'error') then
    raise exception 'invalid_email_status' using errcode = '22023';
  end if;
  update public.pentest_followups
     set email_status = p_status,
         email_error = case when p_status = 'error' then 'Delivery failed' else null end
   where id = p_followup_id
     and user_id = auth.uid()
     and email_status = 'pending';
  if not found then
    raise exception 'followup_not_found_or_not_editable' using errcode = 'P0002';
  end if;
end;
$$;

revoke all on function public.update_followup_email_status(uuid, text) from public, anon;
grant execute on function public.update_followup_email_status(uuid, text) to authenticated;
