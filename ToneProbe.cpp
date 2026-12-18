#include <juce_audio_processors_headless/juce_audio_processors_headless.h>
#include <juce_audio_formats/juce_audio_formats.h>
#include <iostream>
using namespace juce;
int main(int argc,char** argv) {
    if(argc<4){std::cerr<<"ToneProbe plugin.vst3 component.bin output-folder [input.wav output.wav] [parameter-overrides.json]\n";return 2;}
    ScopedJuceInitialiser_GUI init;
    const File out=File(String::fromUTF8(argv[3]));out.createDirectory();
    AudioPluginFormatManager fm;fm.addFormat(std::make_unique<VST3PluginFormatHeadless>());
    OwnedArray<PluginDescription> ds;fm.getFormat(0)->findAllTypesForFile(ds,String::fromUTF8(argv[1]));
    if(ds.isEmpty()){std::cerr<<"No plugin found\n";return 3;}
    String err;auto p=fm.createPluginInstance(*ds[0],48000,512,err);
    if(!p){std::cerr<<err<<"\n";return 4;}
    p->enableAllBuses();
    MemoryBlock comp;if(File(String::fromUTF8(argv[2])).loadFileAsData(comp)&&comp.getSize()>0){
        XmlElement xml("VST3PluginState");xml.createNewChildElement("IComponent")->addTextElement(comp.toBase64Encoding());
        MemoryBlock wrapped;AudioProcessor::copyXmlToBinary(xml,wrapped);p->setStateInformation(wrapped.getData(),(int)wrapped.getSize());
    }
    if(argc>6){auto v=JSON::parse(File(String::fromUTF8(argv[6])).loadFileAsString());if(auto* o=v.getDynamicObject())for(auto& kv:o->getProperties())for(auto* a:p->getParameters())if(a->getName(200)==kv.name.toString())a->setValueNotifyingHost((float)kv.value);}
    String report="index\tname\tnormalized\ttext\n";
    for(auto* a:p->getParameters())report<<String(a->getParameterIndex())<<"\t"<<a->getName(200)<<"\t"<<String(a->getValue(),10)<<"\t"<<a->getText(a->getValue(),200)<<"\n";
    out.getChildFile("host-parameters.tsv").replaceWithText(report);
    MemoryBlock current;p->getStateInformation(current);out.getChildFile("host-state.bin").replaceWithData(current.getData(),current.getSize());
    std::cout<<"Loaded "<<p->getName()<<"; "<<p->getParameters().size()<<" parameters\n";
    if(argc>5){
        AudioFormatManager af;af.registerBasicFormats();std::unique_ptr<AudioFormatReader> rd(af.createReaderFor(File(String::fromUTF8(argv[4]))));
        if(!rd){std::cerr<<"Cannot read input\n";return 5;}
        const double sr=rd->sampleRate;const int n=(int)rd->lengthInSamples;
        AudioBuffer<float> whole(2,n);rd->read(&whole,0,n,0,true,true);
        p->setPlayConfigDetails(2,2,sr,512);p->setNonRealtime(true);p->prepareToPlay(sr,512);
        AudioBuffer<float> block(jmax(2,p->getTotalNumOutputChannels()),512);MidiBuffer midi;
        // Settle parameter queues and reset silence; all rendering stays offline.
        for(int k=0;k<20;++k){block.clear();p->processBlock(block,midi);}
        auto begin=std::chrono::steady_clock::now();
        for(int pos=0;pos<n;pos+=512){int len=jmin(512,n-pos);block.clear();for(int c=0;c<2;++c)block.copyFrom(c,0,whole,c,pos,len);p->processBlock(block,midi);for(int c=0;c<2;++c)whole.copyFrom(c,pos,block,c,0,len);}
        auto seconds=std::chrono::duration<double>(std::chrono::steady_clock::now()-begin).count();
        out.getChildFile("render-stats.txt").replaceWithText("Name: "+p->getName()+"\nSample rate: "+String(sr)+"\nLatency samples: "+String(p->getLatencySamples())+"\nAudio seconds: "+String(n/sr)+"\nProcessing seconds: "+String(seconds)+"\n");
        MemoryBlock measuredState;p->getStateInformation(measuredState);if(auto xml=AudioProcessor::getXmlFromBinary(measuredState.getData(),(int)measuredState.getSize()))if(auto* component=xml->getChildByName("IComponent")){MemoryBlock bytes;bytes.fromBase64Encoding(component->getAllSubText());out.getChildFile("measured-component.bin").replaceWithData(bytes.getData(),bytes.getSize());}
        p->releaseResources();
        File dest(String::fromUTF8(argv[5]));dest.deleteFile();WavAudioFormat wav;
        std::unique_ptr<AudioFormatWriter> wr(wav.createWriterFor(dest.createOutputStream().release(),sr,2,32,{},0));
        if(!wr||!wr->writeFromAudioSampleBuffer(whole,0,n)){std::cerr<<"Cannot write output\n";return 6;}
        std::cout<<"Rendered "<<n<<" samples, latency "<<p->getLatencySamples()<<"\n";
    }
    return 0;
}
