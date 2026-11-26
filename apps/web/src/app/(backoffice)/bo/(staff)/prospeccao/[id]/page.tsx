import { ProspectScreen } from '@/screens/backoffice/prospecting/ProspectScreen';

export default async function ProspectPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ProspectScreen id={id} />;
}
