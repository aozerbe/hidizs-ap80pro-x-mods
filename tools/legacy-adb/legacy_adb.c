#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <time.h>
#include <unistd.h>
#include <sys/stat.h>
#include <libusb-1.0/libusb.h>

#define ADB_VERSION 0x01000000U
#define ADB_MAXDATA 4096U
#define IO_TIMEOUT 120000

static uint32_t mkid(char a,char b,char c,char d){return (uint32_t)a|((uint32_t)b<<8)|((uint32_t)c<<16)|((uint32_t)d<<24);}
static void le32(unsigned char*p,uint32_t v){p[0]=v&255;p[1]=(v>>8)&255;p[2]=(v>>16)&255;p[3]=(v>>24)&255;}
static uint32_t rd32(const unsigned char*p){return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);}
static void cmdprint(uint32_t cmd,char out[5]){out[0]=cmd&255;out[1]=(cmd>>8)&255;out[2]=(cmd>>16)&255;out[3]=(cmd>>24)&255;out[4]=0;for(int i=0;i<4;i++)if(out[i]<32||out[i]>126)out[i]='?';}

typedef struct {
    libusb_context *ctx;
    libusb_device_handle *h;
    unsigned char ep_in, ep_out;
    uint32_t next_local_id;
} adbusb;

typedef struct {
    uint32_t cmd,arg0,arg1,len,checksum,magic;
    unsigned char *data;
} amsg;

static void free_msg(amsg*m){free(m->data);m->data=NULL;}

static int bulk_write_exact(adbusb*a,const unsigned char*buf,int len){
    int off=0;
    while(off<len){
        int x=0;
        int r=libusb_bulk_transfer(a->h,a->ep_out,(unsigned char*)buf+off,len-off,&x,IO_TIMEOUT);
        if(r||x<=0) {fprintf(stderr,"bulk_write rc=%d(%s) x=%d off=%d len=%d\n",r,libusb_error_name(r),x,off,len);return -1;}
        off+=x;
    }
    return 0;
}

static int bulk_read_exact(adbusb*a,unsigned char*buf,int len){
    int off=0;
    while(off<len){
        int x=0;
        int r=libusb_bulk_transfer(a->h,a->ep_in,buf+off,len-off,&x,IO_TIMEOUT);
        if(r||x<=0) {fprintf(stderr,"bulk_read rc=%d(%s) x=%d off=%d len=%d\n",r,libusb_error_name(r),x,off,len);return -1;}
        off+=x;
    }
    return 0;
}

static int send_msg(adbusb*a,uint32_t cmd,uint32_t arg0,uint32_t arg1,const unsigned char*data,uint32_t len){
    unsigned char hdr[24];
    uint32_t sum=0;
    for(uint32_t i=0;i<len;i++) sum+=data[i];
    le32(hdr+0,cmd);le32(hdr+4,arg0);le32(hdr+8,arg1);le32(hdr+12,len);le32(hdr+16,sum);le32(hdr+20,cmd^0xffffffffU);
    if(bulk_write_exact(a,hdr,24)) return -1;
    if(len && bulk_write_exact(a,data,(int)len)) return -1;
    return 0;
}

static int recv_msg(adbusb*a,amsg*m){
    unsigned char hdr[24];
    memset(m,0,sizeof(*m));
    if(bulk_read_exact(a,hdr,24)) return -1;
    m->cmd=rd32(hdr+0);m->arg0=rd32(hdr+4);m->arg1=rd32(hdr+8);m->len=rd32(hdr+12);m->checksum=rd32(hdr+16);m->magic=rd32(hdr+20);
    if(m->magic!=(m->cmd^0xffffffffU)){
        char n[5];cmdprint(m->cmd,n);
        fprintf(stderr,"bad magic for %s cmd=%08x magic=%08x\n",n,m->cmd,m->magic);return -1;
    }
    if(m->len>1024*1024){fprintf(stderr,"implausible payload len %u\n",m->len);return -1;}
    if(m->len){
        m->data=malloc(m->len);
        if(!m->data){fprintf(stderr,"malloc failed\n");return -1;}
        if(bulk_read_exact(a,m->data,(int)m->len)){free_msg(m);return -1;}
        uint32_t sum=0;for(uint32_t i=0;i<m->len;i++)sum+=m->data[i];
        if(sum!=m->checksum){fprintf(stderr,"bad checksum got=%08x want=%08x len=%u\n",sum,m->checksum,m->len);free_msg(m);return -1;}
    }
    return 0;
}

static void log_msg(const char*prefix,const amsg*m){char n[5];cmdprint(m->cmd,n);fprintf(stderr,"%s cmd=%s arg0=%08x arg1=%08x len=%u\n",prefix,n,m->arg0,m->arg1,m->len);}

static int discover_endpoints(adbusb*a){
    struct libusb_config_descriptor *cfg=NULL;
    a->ep_in=a->ep_out=0;
    if(libusb_get_config_descriptor(libusb_get_device(a->h),0,&cfg)!=0) return -1;
    for(int i=0;i<cfg->bNumInterfaces;i++){
        const struct libusb_interface *iface=&cfg->interface[i];
        for(int alt=0;alt<iface->num_altsetting;alt++){
            const struct libusb_interface_descriptor *idesc=&iface->altsetting[alt];
            for(int e=0;e<idesc->bNumEndpoints;e++){
                const struct libusb_endpoint_descriptor *ep=&idesc->endpoint[e];
                if((ep->bmAttributes&3)!=2) continue;
                if((ep->bEndpointAddress&0x80)&&!a->ep_in)a->ep_in=ep->bEndpointAddress;
                if(!(ep->bEndpointAddress&0x80)&&!a->ep_out)a->ep_out=ep->bEndpointAddress;
            }
        }
    }
    libusb_free_config_descriptor(cfg);
    return (a->ep_in&&a->ep_out)?0:-1;
}

static int adb_connect(adbusb*a){
    memset(a,0,sizeof(*a));
    a->next_local_id=(uint32_t)((time(NULL)^getpid())&0x7fff)+1;
    int r=libusb_init(&a->ctx);
    if(r){fprintf(stderr,"libusb_init %s\n",libusb_error_name(r));return -1;}
    a->h=libusb_open_device_with_vid_pid(a->ctx,0x18d1,0x0d02);
    if(!a->h){fprintf(stderr,"device 18d1:0d02 not found\n");libusb_exit(a->ctx);return -1;}
    if(libusb_kernel_driver_active(a->h,0)==1) libusb_detach_kernel_driver(a->h,0);
    r=libusb_claim_interface(a->h,0);
    if(r){fprintf(stderr,"claim interface %s\n",libusb_error_name(r));return -1;}
    if(discover_endpoints(a)){fprintf(stderr,"bulk endpoints not found\n");return -1;}
    libusb_clear_halt(a->h,a->ep_in);
    libusb_clear_halt(a->h,a->ep_out);
    static const unsigned char banner[]="host::notadb\0";
    fprintf(stderr,"connect endpoints in=%02x out=%02x\n",a->ep_in,a->ep_out);
    if(send_msg(a,mkid('C','N','X','N'),ADB_VERSION,ADB_MAXDATA,banner,sizeof(banner)-1)) return -1;
    for(int n=0;n<20;n++){
        amsg m;
        if(recv_msg(a,&m)) return -1;
        log_msg("connect_rx",&m);
        if(m.cmd==mkid('C','N','X','N')){
            free_msg(&m);
            return 0;
        }
        if(m.cmd==mkid('A','U','T','H')){fprintf(stderr,"device requested unsupported AUTH\n");free_msg(&m);return -1;}
        if(m.cmd==mkid('W','R','T','E')) send_msg(a,mkid('O','K','A','Y'),m.arg1,m.arg0,NULL,0);
        if(m.cmd==mkid('C','L','S','E')) send_msg(a,mkid('C','L','S','E'),m.arg1,m.arg0,NULL,0);
        free_msg(&m);
    }
    fprintf(stderr,"no CNXN after flushing stale packets\n");
    return -1;
}

static void adb_close(adbusb*a){
    if(a->h){libusb_release_interface(a->h,0);libusb_close(a->h);}
    if(a->ctx)libusb_exit(a->ctx);
}

typedef struct {
    adbusb *a;
    uint32_t local,remote;
    int established,closed;
    unsigned char *buf;
    size_t len,pos,cap;
} adb_stream;

enum { STREAM_NONE=0, STREAM_OKAY=1, STREAM_WRTE=2, STREAM_CLOSE=3, STREAM_ERROR=-1 };

static int stream_append(adb_stream*s,const unsigned char*data,size_t len){
    if(!len)return 0;
    if(s->pos){
        memmove(s->buf,s->buf+s->pos,s->len-s->pos);
        s->len-=s->pos;s->pos=0;
    }
    if(s->len+len>s->cap){
        size_t need=(s->cap?s->cap:8192);
        while(need<s->len+len)need*=2;
        unsigned char*nbuf=realloc(s->buf,need);
        if(!nbuf)return -1;
        s->buf=nbuf;s->cap=need;
    }
    memcpy(s->buf+s->len,data,len);
    s->len+=len;
    return 0;
}

static int stream_pump(adb_stream*s){
    amsg m;
    adbusb*a=s->a;
    if(recv_msg(a,&m))return STREAM_ERROR;
    uint32_t c=m.cmd;
    if(c==mkid('C','N','X','N')){
        free_msg(&m);
        return STREAM_NONE;
    }
    if((c==mkid('O','K','A','Y')||c==mkid('W','R','T','E')||c==mkid('C','L','S','E'))&&m.arg1!=s->local){
        log_msg("stream_ignore_stale",&m);
        if(c==mkid('W','R','T','E'))send_msg(a,mkid('O','K','A','Y'),m.arg1,m.arg0,NULL,0);
        if(c==mkid('C','L','S','E'))send_msg(a,mkid('C','L','S','E'),m.arg1,m.arg0,NULL,0);
        free_msg(&m);
        return STREAM_NONE;
    }
    if(c==mkid('O','K','A','Y')){
        if(!s->remote)s->remote=m.arg0;
        free_msg(&m);
        return STREAM_OKAY;
    }
    if(c==mkid('W','R','T','E')){
        if(!s->remote)s->remote=m.arg0;
        int bad=stream_append(s,m.data,m.len);
        if(send_msg(a,mkid('O','K','A','Y'),s->local,m.arg0,NULL,0))bad=1;
        free_msg(&m);
        return bad?STREAM_ERROR:STREAM_WRTE;
    }
    if(c==mkid('C','L','S','E')){
        s->closed=1;
        send_msg(a,mkid('C','L','S','E'),s->local,m.arg0,NULL,0);
        free_msg(&m);
        return STREAM_CLOSE;
    }
    log_msg("stream_unexpected",&m);
    free_msg(&m);
    return STREAM_ERROR;
}

static void stream_cleanup(adb_stream*s){
    if(s->established&&!s->closed)send_msg(s->a,mkid('C','L','S','E'),s->local,s->remote,NULL,0);
    free(s->buf);
    memset(s,0,sizeof(*s));
}

static int stream_open(adbusb*a,const char*service_name,adb_stream*s){
    memset(s,0,sizeof(*s));
    s->a=a;
    s->local=a->next_local_id++;
    if(!s->local)s->local=a->next_local_id=1;
    size_t slen=strlen(service_name)+1;
    if(send_msg(a,mkid('O','P','E','N'),s->local,0,(const unsigned char*)service_name,(uint32_t)slen))return -1;
    for(int guard=0;guard<100;guard++){
        int ev=stream_pump(s);
        if(ev==STREAM_OKAY){s->established=1;return 0;}
        if(ev==STREAM_ERROR||ev==STREAM_CLOSE)return -1;
    }
    return -1;
}

static int stream_wait_write_okay(adb_stream*s){
    for(int guard=0;guard<200;guard++){
        int ev=stream_pump(s);
        if(ev==STREAM_OKAY)return 0;
        if(ev==STREAM_ERROR||ev==STREAM_CLOSE)return -1;
    }
    return -1;
}

static int stream_write(adb_stream*s,const unsigned char*data,size_t len){
    size_t off=0;
    do{
        size_t n=len-off;
        if(n>ADB_MAXDATA)n=ADB_MAXDATA;
        if(send_msg(s->a,mkid('W','R','T','E'),s->local,s->remote,data+off,(uint32_t)n))return -1;
        if(stream_wait_write_okay(s))return -1;
        off+=n;
    }while(off<len);
    return 0;
}

static long stream_read(adb_stream*s,unsigned char*out,size_t want){
    for(;;){
        size_t avail=s->len-s->pos;
        if(avail){
            size_t n=avail<want?avail:want;
            memcpy(out,s->buf+s->pos,n);
            s->pos+=n;
            if(s->pos==s->len)s->pos=s->len=0;
            return (long)n;
        }
        if(s->closed)return 0;
        int ev=stream_pump(s);
        if(ev==STREAM_ERROR)return -1;
    }
}

static int stream_read_exact(adb_stream*s,unsigned char*out,size_t want){
    size_t got=0;
    while(got<want){
        long n=stream_read(s,out+got,want-got);
        if(n<=0)return -1;
        got+=(size_t)n;
    }
    return 0;
}

#define SYNC_OPEN_FAILED 60
#define SYNC_CHUNK 3072

static int sync_request(adb_stream*s,uint32_t id,const char*path){
    size_t plen=strlen(path);
    if(plen>1024)return -1;
    unsigned char req[8+1024];
    le32(req,id);le32(req+4,(uint32_t)plen);
    memcpy(req+8,path,plen);
    return stream_write(s,req,plen+8);
}

static int sync_read_status(adb_stream*s){
    unsigned char hdr[8];
    if(stream_read_exact(s,hdr,8))return 51;
    uint32_t id=rd32(hdr),len=rd32(hdr+4);
    if(len>1024*1024)return 52;
    char *msg=NULL;
    if(len){
        msg=malloc(len+1);
        if(!msg)return 53;
        if(stream_read_exact(s,(unsigned char*)msg,len)){free(msg);return 54;}
        msg[len]=0;
    }
    if(id==mkid('O','K','A','Y')){free(msg);return 0;}
    if(id==mkid('F','A','I','L')){
        fprintf(stderr,"sync remote error: %s\n",msg?msg:"unknown");
        free(msg);
        return 55;
    }
    fprintf(stderr,"sync unexpected status %.4s len=%u\n",(char*)&id,len);
    free(msg);
    return 56;
}

static int sync_push_file(adbusb*a,const char*localfile,const char*remotepath){
    struct stat st;
    if(stat(localfile,&st)){fprintf(stderr,"stat %s: %s\n",localfile,strerror(errno));return 21;}
    FILE*in=fopen(localfile,"rb");
    if(!in){fprintf(stderr,"open input %s: %s\n",localfile,strerror(errno));return 21;}
    adb_stream s;
    if(stream_open(a,"sync:",&s)){fclose(in);return SYNC_OPEN_FAILED;}
    size_t namelen=strlen(remotepath)+24;
    char*name=malloc(namelen);
    if(!name){stream_cleanup(&s);fclose(in);return 61;}
    snprintf(name,namelen,"%s,0%o",remotepath,(unsigned)(st.st_mode&0777));
    int rc=0;
    if(sync_request(&s,mkid('S','E','N','D'),name)){rc=62;goto out;}
    for(;;){
        unsigned char packet[8+SYNC_CHUNK];
        size_t n=fread(packet+8,1,SYNC_CHUNK,in);
        if(n){
            le32(packet,mkid('D','A','T','A'));le32(packet+4,(uint32_t)n);
            if(stream_write(&s,packet,n+8)){rc=63;goto out;}
        }
        if(n<SYNC_CHUNK)break;
    }
    if(ferror(in)){rc=64;goto out;}
    unsigned char done[8];
    le32(done,mkid('D','O','N','E'));le32(done+4,(uint32_t)st.st_mtime);
    if(stream_write(&s,done,8)){rc=65;goto out;}
    rc=sync_read_status(&s);
out:
    free(name);
    stream_cleanup(&s);
    fclose(in);
    return rc;
}

static int sync_pull_file(adbusb*a,const char*outfile,const char*remotepath){
    FILE*out=fopen(outfile,"wb");
    if(!out){fprintf(stderr,"open output %s: %s\n",outfile,strerror(errno));return 11;}
    adb_stream s;
    if(stream_open(a,"sync:",&s)){fclose(out);return SYNC_OPEN_FAILED;}
    int rc=0;
    if(sync_request(&s,mkid('R','E','C','V'),remotepath)){rc=71;goto out;}
    for(;;){
        unsigned char hdr[8];
        if(stream_read_exact(&s,hdr,8)){rc=72;goto out;}
        uint32_t id=rd32(hdr),len=rd32(hdr+4);
        if(len>1024*1024){rc=73;goto out;}
        if(id==mkid('D','A','T','A')){
            unsigned char*buf=malloc(len?len:1);
            if(!buf){rc=74;goto out;}
            if(stream_read_exact(&s,buf,len)){free(buf);rc=75;goto out;}
            if(len&&fwrite(buf,1,len,out)!=len){free(buf);rc=76;goto out;}
            free(buf);
        }else if(id==mkid('D','O','N','E')){
            rc=0;goto out;
        }else if(id==mkid('F','A','I','L')){
            char*msg=malloc(len+1);
            if(msg){
                if(stream_read_exact(&s,(unsigned char*)msg,len))len=0;
                msg[len]=0;
                fprintf(stderr,"sync remote error: %s\n",msg);
                free(msg);
            }
            rc=77;goto out;
        }else{
            fprintf(stderr,"sync unexpected packet %.4s len=%u\n",(char*)&id,len);
            rc=78;goto out;
        }
    }
out:
    stream_cleanup(&s);
    if(fclose(out)&&!rc)rc=79;
    return rc;
}

static int run_shell_stream(adbusb*a,const char*command,const char*outfile){
    size_t slen=strlen(command)+7;
    unsigned char *service=malloc(slen+1);
    if(!service)return 10;
    memcpy(service,"shell:",6);
    memcpy(service+6,command,strlen(command));
    service[slen-1]=0;
    uint32_t local=a->next_local_id++;
    if(local==0)local=a->next_local_id=1;
    uint32_t remote=0;
    int established=0,result=1;
    FILE*out=fopen(outfile,"wb");
    if(!out){fprintf(stderr,"open output %s: %s\n",outfile,strerror(errno));free(service);return 11;}
    if(send_msg(a,mkid('O','P','E','N'),local,0,service,(uint32_t)slen)){fclose(out);free(service);return 12;}
    free(service);
    for(;;){
        amsg m;
        if(recv_msg(a,&m)){fprintf(stderr,"stream recv failed local=%u\n",local);break;}
        uint32_t c=m.cmd;
        if(c==mkid('C','N','X','N')){
            log_msg("stream_ignore_cnxn",&m);
            free_msg(&m);
            continue;
        }
        if((c==mkid('O','K','A','Y')||c==mkid('W','R','T','E')||c==mkid('C','L','S','E')) && m.arg1!=local){
            log_msg("stream_ignore_stale",&m);
            if(c==mkid('W','R','T','E')) send_msg(a,mkid('O','K','A','Y'),m.arg1,m.arg0,NULL,0);
            if(c==mkid('C','L','S','E')) send_msg(a,mkid('C','L','S','E'),m.arg1,m.arg0,NULL,0);
            free_msg(&m);
            continue;
        }
        if(c==mkid('O','K','A','Y')){
            remote=m.arg0;
            established=1;
            log_msg("stream_okay",&m);
            free_msg(&m);
            continue;
        }
        if(c==mkid('W','R','T','E')){
            if(m.len&&fwrite(m.data,1,m.len,out)!=m.len){fprintf(stderr,"output write failed\n");free_msg(&m);break;}
            uint32_t rremote=remote?remote:m.arg0;
            if(send_msg(a,mkid('O','K','A','Y'),local,rremote,NULL,0)){free_msg(&m);break;}
            free_msg(&m);
            continue;
        }
        if(c==mkid('C','L','S','E')){
            uint32_t rremote=remote?remote:m.arg0;
            log_msg("stream_close",&m);
            send_msg(a,mkid('C','L','S','E'),local,rremote,NULL,0);
            free_msg(&m);
            result=established?0:2;
            break;
        }
        log_msg("stream_unexpected",&m);
        free_msg(&m);
        result=3;
        break;
    }
    fclose(out);
    return result;
}


static int probe_open_stream(adbusb*a,const char*service_name){
    size_t namelen=strlen(service_name);
    uint32_t len=(uint32_t)namelen+1;
    unsigned char *service=malloc(len);
    if(!service)return 10;
    memcpy(service,service_name,namelen);
    service[namelen]=0;
    uint32_t local=a->next_local_id++;
    if(local==0)local=a->next_local_id=1;
    fprintf(stderr,"probe_open local=%u service=%s len=%u\n",local,service_name,len);
    if(send_msg(a,mkid('O','P','E','N'),local,0,service,len)){free(service);return 12;}
    free(service);
    int got=0;
    for(int i=0;i<3;i++){
        amsg m;
        if(recv_msg(a,&m)){fprintf(stderr,"probe recv timeout/error after %d messages\n",got);break;}
        log_msg("probe_rx",&m);
        got++;
        if(m.cmd==mkid('C','N','X','N')){
            free_msg(&m);
            i--;
            continue;
        }
        if(m.cmd==mkid('O','K','A','Y')){
            uint32_t remote=m.arg0;
            free_msg(&m);
            send_msg(a,mkid('C','L','S','E'),local,remote,NULL,0);
            return 0;
        }
        if(m.cmd==mkid('C','L','S','E')){
            uint32_t remote=m.arg0;
            free_msg(&m);
            send_msg(a,mkid('C','L','S','E'),local,remote,NULL,0);
            return 4;
        }
        if(m.cmd==mkid('W','R','T','E')){
            uint32_t remote=m.arg0;
            free_msg(&m);
            send_msg(a,mkid('O','K','A','Y'),local,remote,NULL,0);
            send_msg(a,mkid('C','L','S','E'),local,remote,NULL,0);
            return 0;
        }
        free_msg(&m);
    }
    return got?5:1;
}

static char *shell_quote(const char*s){
    size_t n=3;
    for(const char*p=s;*p;p++)n+=(*p=='\'')?4:1;
    char*q=malloc(n),*w=q;
    if(!q)return NULL;
    *w++='\'';
    for(const char*p=s;*p;p++)if(*p=='\''){memcpy(w,"'\\''",4);w+=4;}else *w++=*p;
    *w++='\'';*w=0;
    return q;
}


static int write_file_stream(adbusb*a,const char*localfile,const char*remotepath){
    char*quoted=shell_quote(remotepath);
    if(!quoted)return 20;
    FILE*probe=fopen(localfile,"rb");
    if(!probe){free(quoted);return 21;}
    fseek(probe,0,SEEK_END);
    long fsize=ftell(probe);
    fclose(probe);
    size_t cmdlen=strlen(quoted)+80;
    char*shellcmd=malloc(cmdlen+1);
    if(!shellcmd){free(quoted);return 20;}
    /* Read a byte-exact fixed length. Unlike cat, dd exits by itself after
       the payload, avoiding the legacy adbd close/flush race. */
    snprintf(shellcmd,cmdlen+1,"dd of=%s bs=1 count=%ld",quoted,fsize);
    free(quoted);
    size_t slen=strlen(shellcmd)+7;
    unsigned char *service=malloc(slen+1);
    if(!service){free(shellcmd);return 20;}
    memcpy(service,"shell:",6);
    memcpy(service+6,shellcmd,strlen(shellcmd));
    service[slen-1]=0;
    free(shellcmd);
    FILE*in=fopen(localfile,"rb");
    if(!in){fprintf(stderr,"open input %s: %s\n",localfile,strerror(errno));free(service);return 21;}
    uint32_t local=a->next_local_id++;
    if(local==0)local=a->next_local_id=1;
    uint32_t remote=0;
    int established=0,result=1;
    if(send_msg(a,mkid('O','P','E','N'),local,0,service,(uint32_t)slen)){fclose(in);free(service);return 22;}
    free(service);
    /* Wait for the shell stream to be established. */
    for(int guard=0;guard<50 && !established;guard++){
        amsg m;
        if(recv_msg(a,&m)){fprintf(stderr,"push open recv failed\n");fclose(in);return 23;}
        if(m.cmd==mkid('O','K','A','Y')&&m.arg1==local){
            remote=m.arg0;established=1;free_msg(&m);break;
        }
        if(m.cmd==mkid('W','R','T','E')&&m.arg1==local){
            if(m.len) fwrite(m.data,1,m.len,stderr);
            send_msg(a,mkid('O','K','A','Y'),local,m.arg0,NULL,0);
        }
        if(m.cmd==mkid('C','L','S','E')&&m.arg1==local){
            send_msg(a,mkid('C','L','S','E'),local,m.arg0,NULL,0);
            free_msg(&m);fclose(in);return 24;
        }
        free_msg(&m);
    }
    if(!established){fclose(in);return 25;}

    unsigned char buf[4096];
    for(;;){
        size_t n=fread(buf,1,sizeof(buf),in);
        if(n){
            if(send_msg(a,mkid('W','R','T','E'),local,remote,buf,(uint32_t)n)){fclose(in);return 26;}
            int got_okay=0;
            for(int guard=0;guard<100 && !got_okay;guard++){
                amsg m;
                if(recv_msg(a,&m)){fprintf(stderr,"push data recv failed\n");fclose(in);return 27;}
                if(m.cmd==mkid('O','K','A','Y')&&m.arg1==local){got_okay=1;free_msg(&m);break;}
                if(m.cmd==mkid('W','R','T','E')&&m.arg1==local){
                    if(m.len) fwrite(m.data,1,m.len,stderr);
                    send_msg(a,mkid('O','K','A','Y'),local,m.arg0,NULL,0);
                }else if(m.cmd==mkid('C','L','S','E')&&m.arg1==local){
                    send_msg(a,mkid('C','L','S','E'),local,m.arg0,NULL,0);
                    free_msg(&m);fclose(in);return 28;
                }
                free_msg(&m);
            }
            if(!got_okay){fclose(in);return 29;}
        }
        if(n<sizeof(buf))break;
    }
    fclose(in);
    /* dd exits after the fixed byte count, so wait for the remote stream
       close before allowing the next batch command to use the file. */
    for(int guard=0;guard<2000;guard++){
        amsg m;
        if(recv_msg(a,&m)){fprintf(stderr,"push final recv failed\n");return 31;}
        if(m.cmd==mkid('W','R','T','E')&&m.arg1==local){
            send_msg(a,mkid('O','K','A','Y'),local,m.arg0,NULL,0);
        }else if(m.cmd==mkid('C','L','S','E')&&m.arg1==local){
            send_msg(a,mkid('C','L','S','E'),local,m.arg0,NULL,0);
            free_msg(&m);
            return 0;
        }
        free_msg(&m);
    }
    send_msg(a,mkid('C','L','S','E'),local,remote,NULL,0);
    return 32;
    return result;
}

int main(int argc,char**argv){
    if(argc!=3){fprintf(stderr,"usage: %s BATCHFILE STATUSLOG\n",argv[0]);return 64;}
    FILE*batch=fopen(argv[1],"r");
    if(!batch){fprintf(stderr,"open batch: %s\n",strerror(errno));return 65;}
    FILE*status=fopen(argv[2],"w");
    if(!status){fprintf(stderr,"open status: %s\n",strerror(errno));return 65;}
    adbusb a;
    if(adb_connect(&a)){fprintf(status,"connect\tfail\n");fclose(status);fclose(batch);return 1;}
    fprintf(status,"connect\tok\n");
    char line[8192];
    int overall=0;
    while(fgets(line,sizeof(line),batch)){
        line[strcspn(line,"\r\n")]=0;
        if(!line[0]||line[0]=='#')continue;
        char*op=strtok(line,"\t");
        char*one=strtok(NULL,"\t");
        char*two=strtok(NULL,"");
        if(!op||!one||!two){fprintf(status,"parse\tfail\n");overall=2;break;}
        int rc;
        if(!strcmp(op,"exec")){
            rc=run_shell_stream(&a,two,one);
            fprintf(status,"exec\t%s\t%d\n",one,rc);
        }else if(!strcmp(op,"probe")){
            rc=probe_open_stream(&a,two);
            fprintf(status,"probe\t%s\t%d\n",two,rc);
        }else if(!strcmp(op,"pull")){
            rc=sync_pull_file(&a,one,two);
            if(rc==SYNC_OPEN_FAILED){
                char*quoted=shell_quote(two);
                if(!quoted){fprintf(status,"pull\t%s\t20\n",one);overall=2;break;}
                size_t len=strlen(quoted)+5;
                char*cmd=malloc(len+1);
                snprintf(cmd,len+1,"cat %s",quoted);
                free(quoted);
                rc=run_shell_stream(&a,cmd,one);
                free(cmd);
            }
            fprintf(status,"pull\t%s\t%d\n",one,rc);
        }else if(!strcmp(op,"push")){
            rc=sync_push_file(&a,one,two);
            if(rc==SYNC_OPEN_FAILED)rc=write_file_stream(&a,one,two);
            fprintf(status,"push\t%s\t%s\t%d\n",one,two,rc);
        }else{
            fprintf(status,"unknown\t%s\n",op);overall=2;break;
        }
        fflush(status);
        if(rc){overall=rc;break;}
    }
    fprintf(status,"done\t%d\n",overall);
    fclose(status);
    fclose(batch);
    adb_close(&a);
    return overall;
}
