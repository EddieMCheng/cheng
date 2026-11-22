"""Small from-scratch image-to-primitive model."""
import functools
import json
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from torch import nn
from torch.utils.data import DataLoader, Dataset

from compare import CODEC_POLICY, TOLERANCE, digest
from scene import KINDS, MAX_SHAPES, Shape, serialize

BOS, EOS, PAD = 256+len(KINDS), 257+len(KINDS), 258+len(KINDS)
VOCAB = PAD+1
STEPS = MAX_SHAPES*9+2


def tokens(shapes):
    return [BOS,*(value for s in shapes for value in (256+KINDS.index(s.kind),*s.values())),EOS]


def image_tensor(image):
    array=np.array(image.convert('RGB').resize((96,96),Image.Resampling.LANCZOS))
    return torch.from_numpy(array).permute(2,0,1).float()/255


def eligible(record, path):
    report=record['comparison']
    shapes=[Shape(*row) for row in record['shapes']]
    f=serialize(shapes)
    best=report['smallest']
    if (not report['accepted'] or not report['quality_passed'] or
            report['f_error']>CODEC_POLICY['max_error'] or
            best['error']>report['f_error']+TOLERANCE or
            len(f.encode('utf-8'))!=report['f_bytes'] or
            report['f_bytes']>best['bytes'] or f!=record['f'] or
            json.dumps(record['policy'],sort_keys=True)!=json.dumps(CODEC_POLICY,sort_keys=True)):
        raise ValueError(f'Ineligible training record {record["image"]}; regenerate with the current gate')
    image_path=path/record['image']
    if image_path.parent.resolve()!=path.resolve():
        raise ValueError('Dataset image must be in the dataset directory')
    if digest(image_path.read_bytes())!=record['image_sha256']:
        raise ValueError(f'Dataset image changed: {image_path}')
    return shapes


class Pairs(Dataset):
    def __init__(self, directory, split, discoveries=()):
        directory=Path(directory)
        def records(path):
            return [json.loads(line) for line in (path/'pairs.jsonl').read_text().splitlines()]
        base=records(directory)
        decisions=[json.loads(line) for line in (directory/'decisions.jsonl').read_text().splitlines()]
        held_f={r['f'] for r in decisions if r['split']!='train'}
        held_image={r['image_sha256'] for r in decisions if r['split']!='train'}
        self.items=[]
        self.fingerprints=set()
        seen=set()
        groups=[(directory,base)]
        if split=='train':
            groups.extend((path,records(path)) for path in discoveries)
        for path,group in groups:
            for record in group:
                f,sha=record['f'],record['image_sha256']
                if (record['split']!=split or (split=='train' and (f in held_f or sha in held_image))
                        or (f,sha) in seen):
                    continue
                label=tokens(eligible(record,path))
                self.items.append((path/record['image'],label))
                self.fingerprints.add(sha)
                seen.add((f,sha))

    def __len__(self):
        return len(self.items)

    @functools.lru_cache(maxsize=128)
    def __getitem__(self,i):
        filename, target=self.items[i]
        with Image.open(filename) as image:
            return image_tensor(image),torch.tensor(target)


def collate(batch):
    images,seqs=zip(*batch)
    return torch.stack(images),nn.utils.rnn.pad_sequence(seqs,batch_first=True,padding_value=PAD)


class VDModel(nn.Module):
    def __init__(self, width=96):
        super().__init__()
        self.encoder=nn.Sequential(nn.Conv2d(3,32,5,2,2),nn.GELU(),
                                   nn.Conv2d(32,64,3,2,1),nn.GELU(),
                                   nn.Conv2d(64,width,3,2,1),nn.GELU(),
                                   nn.AdaptiveAvgPool2d((6,6)),nn.Flatten(2))
        self.image_positions=nn.Parameter(torch.randn(1,36,width)*.02)
        self.symbols=nn.Embedding(VOCAB,width,padding_idx=PAD)
        self.positions=nn.Embedding(STEPS,width)
        layer=nn.TransformerDecoderLayer(width,4,width*3,batch_first=True)
        self.decoder=nn.TransformerDecoder(layer,2)
        self.output=nn.Linear(width,VOCAB)

    def encode(self,images):
        return self.encoder(images).transpose(1,2)+self.image_positions

    def decode(self,memory,seq):
        n=seq.size(1)
        mask=torch.ones(n,n,device=seq.device,dtype=torch.bool).triu(1)
        x=self.symbols(seq)+self.positions(torch.arange(n,device=seq.device))
        return self.output(self.decoder(x,memory,tgt_mask=mask))

    def forward(self,images,seq):
        return self.decode(self.encode(images),seq)


def allowed(prefix):
    count,offset=divmod(len(prefix)-1,9)
    if offset==0:
        return ([EOS] if count else [])+([] if count==MAX_SHAPES else list(range(256,BOS)))
    kind=KINDS[prefix[-offset]-256]
    if offset==5:
        if kind=='polygon':
            return list(range(3,13))+([] if prefix[-1]%2==0 else list(range(19,29)))
        return list(range(2,33)) if kind=='repeat' else [0]
    if offset==3:
        if kind=='point':
            return [0]
        if kind=='bar':
            return list(range(1,161))
        if kind!='line':
            return list(range(1,256))
    if offset==4 and kind=='bar':
        return list(range(1,256))
    if offset==4 and kind=='ring':
        return [0,1,2]
    if offset==4 and kind in ('point','triangle'):
        return [0]
    return list(range(256))


@torch.inference_mode()
def predict(model,image,beam=4):
    device=next(model.parameters()).device
    memory=model.encode(image_tensor(image).unsqueeze(0).to(device))
    active=[(0.,[BOS])]
    done=[]
    while active:
        scores,seqs=zip(*active)
        seq=torch.tensor(seqs,device=device)
        logits=model.decode(memory.expand(len(active),-1,-1),seq)[:,-1].log_softmax(-1)
        candidates=[]
        for i,(score,prefix) in enumerate(active):
            legal=allowed(prefix)
            values,indices=torch.topk(logits[i,legal], min(beam,len(legal)))
            for value,j in zip(values.tolist(),indices.tolist()):
                item=(score+value,prefix+[legal[j]])
                if legal[j]==EOS:
                    done.append(item)
                else:
                    candidates.append(item)
        active=sorted(candidates,key=lambda item:-item[0])[:beam]
        if len(done)>=beam and (not active or sorted(done,reverse=True)[beam-1][0]>=active[0][0]):
            break
    answers=[]
    for _,seq in sorted(done,key=lambda item:-item[0])[:beam]:
        body=seq[1:-1]
        answers.append([Shape(KINDS[body[i]-256],*body[i+1:i+9]) for i in range(0,len(body),9)])
    return answers


def ordinal_loss(output, target):
    """Give credit to nearby x, y, radius, and RGB values during training."""
    log_probs = output.log_softmax(-1)
    exact = -log_probs.gather(-1,target.unsqueeze(-1)).squeeze(-1)
    positions = torch.arange(target.size(1),device=target.device)%9
    coordinate = (positions>=1)&(positions<=3)
    continuous = (target<256) & (coordinate | (positions>=6))
    offsets = torch.tensor([-4,-2,2,4],device=target.device)
    neighbors = (target[continuous].unsqueeze(-1)+offsets).clamp(0,255)
    nearby = -log_probs[continuous].gather(-1,neighbors).mean(-1)
    return exact[target!=PAD].sum()+.2*(nearby-exact[continuous]).sum()


def train(directory, checkpoint, epochs, batch, device, seed, discoveries=(), ordinal=False):
    torch.manual_seed(seed)
    torch.set_num_threads(min(4,torch.get_num_threads()))
    train_set=Pairs(directory,'train',discoveries)
    val_set=Pairs(directory,'validation')
    if not len(train_set) or not len(val_set):
        raise ValueError('Need accepted training and held-out validation examples')
    train_loader=DataLoader(train_set,batch_size=batch,shuffle=True,collate_fn=collate)
    val_loader=DataLoader(val_set,batch_size=batch,collate_fn=collate)
    model=VDModel().to(device)
    optimizer=torch.optim.AdamW(model.parameters(),lr=3e-4)
    criterion=nn.CrossEntropyLoss(ignore_index=PAD,reduction='sum')
    best=float('inf')

    def run(loader, update):
        model.train(update)
        items=loss_sum=0
        with torch.set_grad_enabled(update):
            for images,seq in loader:
                images,seq=images.to(device),seq.to(device)
                output=model(images,seq[:,:-1])
                y=seq[:,1:]
                loss = ordinal_loss(output,y) if update and ordinal else criterion(output.flatten(0,1),y.flatten())
                n=int((y!=PAD).sum())
                if update:
                    optimizer.zero_grad()
                    (loss/n).backward()
                    nn.utils.clip_grad_norm_(model.parameters(),1)
                    optimizer.step()
                loss_sum+=float(loss.detach())
                items+=n
        return loss_sum/items

    for epoch in range(epochs):
        a,b=run(train_loader,True),run(val_loader,False)
        print(f'epoch {epoch+1}: train {a:.3f}, validation {b:.3f}',flush=True)
        if b<best:
            best=b
            checkpoint.parent.mkdir(parents=True,exist_ok=True)
            pending = checkpoint.with_suffix(checkpoint.suffix+'.pending')
            torch.save({'version':2,'state':model.state_dict(),'training_pairs':len(train_set),
                        'validation_pairs':len(val_set),'epoch':epoch+1,
                        'training_images':sorted(train_set.fingerprints),'ordinal':ordinal},pending)
            pending.replace(checkpoint)


def load(checkpoint,device):
    torch.set_num_threads(min(4,torch.get_num_threads()))
    weights=torch.load(checkpoint,map_location=device,weights_only=True)
    if weights.get('version')!=2:
        raise ValueError('Unsupported model checkpoint version; retrain with the current VD vocabulary')
    model=VDModel().to(device)
    model.load_state_dict(weights['state'])
    return model.eval()


def training_images(checkpoint):
    weights=torch.load(checkpoint,map_location='cpu',weights_only=True)
    return set(weights.get('training_images',[]))
