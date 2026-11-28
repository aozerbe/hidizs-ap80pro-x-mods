#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <libusb-1.0/libusb.h>

static uint32_t mkid(char a, char b, char c, char d) {
    return (uint32_t)a | ((uint32_t)b << 8) | ((uint32_t)c << 16) | ((uint32_t)d << 24);
}
static void le32(unsigned char *p, uint32_t v) {
    p[0]=v&255; p[1]=(v>>8)&255; p[2]=(v>>16)&255; p[3]=(v>>24)&255;
}
static uint32_t rd32(const unsigned char *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1]<<8) | ((uint32_t)p[2]<<16) | ((uint32_t)p[3]<<24);
}
static void print_cmd(uint32_t cmd, char out[5]) {
    out[0]=cmd&255; out[1]=(cmd>>8)&255; out[2]=(cmd>>16)&255; out[3]=(cmd>>24)&255; out[4]=0;
    for(int i=0;i<4;i++) if(out[i]<32||out[i]>126) out[i]='?';
}
static int send_one(libusb_device_handle *h, unsigned char ep, const unsigned char *buf, int len, const char *label) {
    int x=0;
    int r=libusb_bulk_transfer(h,ep,(unsigned char *)buf,len,&x,2000);
    printf("%s rc=%d (%s) transferred=%d expected=%d\n",label,r,libusb_error_name(r),x,len);
    return r==0 && x==len ? 0 : -1;
}

int main(void) {
    libusb_context *ctx=NULL;
    libusb_device_handle *h=NULL;
    int r=libusb_init(&ctx);
    if(r){fprintf(stderr,"libusb_init: %s\n",libusb_error_name(r));return 2;}
    h=libusb_open_device_with_vid_pid(ctx,0x18d1,0x0d02);
    if(!h){fprintf(stderr,"open: device 18d1:0d02 not found\n");libusb_exit(ctx);return 3;}
    if(libusb_kernel_driver_active(h,0)==1) {
        r=libusb_detach_kernel_driver(h,0);
        fprintf(stderr,"detach kernel driver rc=%d (%s)\n",r,libusb_error_name(r));
    }
    r=libusb_claim_interface(h,0);
    if(r){fprintf(stderr,"claim_interface: %s\n",libusb_error_name(r));libusb_close(h);libusb_exit(ctx);return 4;}

    unsigned char ep_out=0,ep_in=0;
    struct libusb_config_descriptor *cfg=NULL;
    if(libusb_get_config_descriptor(libusb_get_device(h),0,&cfg)==0) {
        for(int i=0;i<cfg->bNumInterfaces;i++) {
            const struct libusb_interface *iface=&cfg->interface[i];
            for(int a=0;a<iface->num_altsetting;a++) {
                const struct libusb_interface_descriptor *idesc=&iface->altsetting[a];
                for(int e=0;e<idesc->bNumEndpoints;e++) {
                    const struct libusb_endpoint_descriptor *ep=&idesc->endpoint[e];
                    if((ep->bmAttributes&3)!=2) continue;
                    if((ep->bEndpointAddress&0x80)&&!ep_in) ep_in=ep->bEndpointAddress;
                    if(!(ep->bEndpointAddress&0x80)&&!ep_out) ep_out=ep->bEndpointAddress;
                }
            }
        }
        libusb_free_config_descriptor(cfg);
    }
    printf("discovered_endpoints in=%02x out=%02x\n",ep_in,ep_out);
    if(!ep_in||!ep_out) goto out;

    for(int which=0;which<2;which++) {
        unsigned char ep=which?ep_in:ep_out;
        unsigned char st[2]={0,0};
        r=libusb_control_transfer(h,0x82,0x00,0,ep,st,2,1000);
        printf("endpoint_%02x initial_status rc=%d status=%02x%02x\n",ep,r,st[1],st[0]);
        r=libusb_clear_halt(h,ep);
        printf("endpoint_%02x clear_halt rc=%d (%s)\n",ep,r,libusb_error_name(r));
    }

    const unsigned char payload[]="host::notadb\0";
    const int payload_len=(int)sizeof(payload)-1+1;
    uint32_t cmd=mkid('C','N','X','N');
    uint32_t sum=0;
    for(int i=0;i<payload_len;i++) sum+=payload[i];
    unsigned char hdr[24];
    le32(hdr+0,cmd);
    le32(hdr+4,0x01000000);
    le32(hdr+8,4096);
    le32(hdr+12,(uint32_t)payload_len);
    le32(hdr+16,sum);
    le32(hdr+20,cmd^0xffffffffU);
    printf("legacy_banner_len=%d checksum=%08x\n",payload_len,sum);
    if(send_one(h,ep_out,hdr,24,"write_cnxn_header")) goto out;
    if(send_one(h,ep_out,payload,payload_len,"write_cnxn_payload")) goto out;

    for(int attempt=0;attempt<5;attempt++) {
        unsigned char rh[24];
        int x=0;
        r=libusb_bulk_transfer(h,ep_in,rh,24,&x,2000);
        printf("read_header%d rc=%d (%s) transferred=%d expected=24\n",attempt,r,libusb_error_name(r),x);
        if(r||x<24) continue;
        uint32_t rcmd=rd32(rh),arg0=rd32(rh+4),arg1=rd32(rh+8),len=rd32(rh+12),chk=rd32(rh+16),magic=rd32(rh+20);
        char name[5]; print_cmd(rcmd,name);
        printf("header cmd=%s hex=%08x arg0=%08x arg1=%08x len=%u checksum=%08x magic=%08x magic_ok=%s\n",
               name,rcmd,arg0,arg1,len,chk,magic,magic==(rcmd^0xffffffffU)?"yes":"no");
        if(len>0&&len<8192) {
            unsigned char data[8192]; int dx=0;
            r=libusb_bulk_transfer(h,ep_in,data,len,&dx,2000);
            printf("read_payload rc=%d (%s) transferred=%d expected=%u\n",r,libusb_error_name(r),dx,len);
            if(dx>0) {
                printf("payload_hex=");
                for(int i=0;i<dx&&i<80;i++) printf("%02x",data[i]);
                printf("\npayload_text=");
                for(int i=0;i<dx&&i<200;i++) putchar(data[i]>=32&&data[i]<=126?data[i]:'.');
                printf("\n");
            }
        }
        break;
    }

out:
    libusb_release_interface(h,0);
    libusb_close(h);
    libusb_exit(ctx);
    return 0;
}
