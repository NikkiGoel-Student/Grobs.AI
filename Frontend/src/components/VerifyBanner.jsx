import { useMutation } from '@tanstack/react-query';
import { useAuth } from '../context/AuthContext';
import { auth, errorText } from '../services/api';
import { Button, Notice } from './ui';

const VerifyBanner = () => {
  const { user } = useAuth();
  const send = useMutation({ mutationFn: auth.resend });
  if (!user || user.email_verified) return null;
  return (
    <Notice tone="info" className="mb-6" action={!send.isSuccess && <Button small variant="secondary" loading={send.isPending} onClick={() => send.mutate()}>Send a new link</Button>}>
      {send.isSuccess ? `We sent a link to ${user.email}.` : send.isError ? errorText(send.error) : 'Please confirm your email address with the link we sent you.'}
    </Notice>
  );
};
export default VerifyBanner;
