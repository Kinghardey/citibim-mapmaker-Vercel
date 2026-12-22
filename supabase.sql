insert into storage.buckets (id, name, public) values ('maps','maps',false);
-- each signed-in user reads and writes only their own folder
create policy "own folder" on storage.objects for all to authenticated
using (bucket_id = 'maps' and (storage.foldername(name))[1] = auth.uid()::text)
with check (bucket_id = 'maps' and (storage.foldername(name))[1] = auth.uid()::text);
