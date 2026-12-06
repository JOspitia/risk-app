-- Renames the risk decision value 'exception' to 'remediation'.
--
-- The decision vocabulary is part of the data model and of the API contract:
-- 'acceptance' and 'exception' were the two values a recorded decision could
-- take (HU-13, section 5). The customer-facing term for the second one is
-- "Remediation", so the stored value is renamed to match what the application
-- shows and what the customer reads in the exported report.
--
-- Existing rows are renamed, not dropped: the decision keeps its meaning, its
-- expiry date and its history entries. The check constraint is replaced so the
-- column accepts the new value and refuses the old one.

alter table public.risks drop constraint if exists risks_decision_check;

update public.risks set decision = 'remediation' where decision = 'exception';

alter table public.risks
  add constraint risks_decision_check
  check (decision is null or decision in ('acceptance', 'remediation'));

-- The write path validates the decision inside the function, so the function
-- is replaced with the same signature and the same body, except for the
-- accepted values. Replacing a function preserves its owner, its ACL and its
-- grants; they are repeated below to keep the closure explicit.
create or replace function public.update_risk_management(
  p_risk_id uuid,
  p_status text,
  p_assignee text,
  p_target_date date,
  p_decision text,
  p_decision_at date,
  p_notes text,
  p_history_note text
)
returns jsonb
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_risk public.risks%rowtype;
  v_previous_status text;
  v_previous_decision text;
  v_previous_decision_at date;
  v_previous_assignee text;
  v_previous_target_date date;
begin
  if auth.uid() is null or not security.user_has_permission('risks.manage') then
    raise exception 'risk_permission_required' using errcode = 'P0905';
  end if;

  select r.* into v_risk
    from public.risks r
    join public.documents d on d.id = r.document_id
   where r.id = p_risk_id
     and d.deleted_at is null
     and security.document_is_visible(d.id);
  if not found then
    raise exception 'risk_not_found' using errcode = 'P0002';
  end if;

  if p_status not in ('open', 'in_remediation', 'pending_retest', 'pending_validation', 'accepted', 'closed') then
    raise exception 'invalid_risk_status' using errcode = 'P0900';
  end if;
  if p_status = 'closed'
     and nullif(btrim(coalesce(p_history_note, p_notes)), '') is null then
    raise exception 'closure_without_validation' using errcode = 'P0901';
  end if;
  if p_decision is not null and p_decision not in ('acceptance', 'remediation') then
    raise exception 'invalid_risk_decision' using errcode = 'P0904';
  end if;
  if p_status = 'accepted'
     and (p_decision is null or p_decision not in ('acceptance', 'remediation') or p_decision_at is null) then
    raise exception 'incomplete_acceptance' using errcode = 'P0902';
  end if;
  v_previous_status := v_risk.status;
  v_previous_decision := v_risk.decision;
  v_previous_decision_at := v_risk.decision_at;
  v_previous_assignee := v_risk.assignee;
  v_previous_target_date := v_risk.target_date;
  update public.risks
     set status = p_status,
         assignee = nullif(btrim(p_assignee), ''),
         target_date = p_target_date,
         decision = p_decision,
         decision_at = p_decision_at,
         notes = p_notes,
         updated_at = now()
   where id = p_risk_id
   returning * into v_risk;

  if v_previous_status is distinct from p_status then
    insert into public.risk_history (
      risk_id, user_id, type, note, previous_status, new_status
    ) values (
      p_risk_id, auth.uid(), 'status', coalesce(p_history_note, p_notes),
      v_previous_status, p_status
    );
  end if;
  if v_previous_decision is distinct from p_decision
     or v_previous_decision_at is distinct from p_decision_at then
    insert into public.risk_history (risk_id, user_id, type, note)
    values (p_risk_id, auth.uid(), 'decision', p_history_note);
  end if;
  if v_previous_assignee is distinct from nullif(btrim(p_assignee), '')
     or v_previous_target_date is distinct from p_target_date then
    insert into public.risk_history (risk_id, user_id, type, note)
    values (p_risk_id, auth.uid(), 'assignment', p_history_note);
  end if;
  if v_previous_status is not distinct from p_status
     and v_previous_decision is not distinct from p_decision
     and v_previous_decision_at is not distinct from p_decision_at
     and v_previous_assignee is not distinct from nullif(btrim(p_assignee), '')
     and v_previous_target_date is not distinct from p_target_date then
    insert into public.risk_history (risk_id, user_id, type, note)
    values (p_risk_id, auth.uid(), 'note', p_history_note);
  end if;

  return to_jsonb(v_risk);
end;
$$;

revoke execute on function public.update_risk_management(uuid, text, text, date, text, date, text, text) from public;
revoke execute on function public.update_risk_management(uuid, text, text, date, text, date, text, text) from anon;
grant execute on function public.update_risk_management(uuid, text, text, date, text, date, text, text) to authenticated;
