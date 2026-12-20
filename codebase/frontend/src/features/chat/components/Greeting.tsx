import { BrandText } from '@/components/brand/BrandText';

/** Home greeting: brand-colored "Hello, there" with a soft fade-up. */
export function Greeting() {
  return (
    <div className="px-1">
      <h1 className="animate-fade-up text-[34px] font-normal leading-[42px] tracking-[-0.5px] sm:text-[45px] sm:leading-[52px]">
        <BrandText>Hello, there</BrandText>
      </h1>
      <p
        className="animate-fade-up mt-1 text-[28px] font-normal leading-9 tracking-[-0.25px] text-on-surface-variant sm:text-[36px] sm:leading-[44px]"
        style={{ animationDelay: '120ms' }}
      >
        How can I help you today?
      </p>
    </div>
  );
}
